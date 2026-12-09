"""Durable strategy-result storage: MongoDB canonical, SQLite as the local/offline fallback.

The two backends store the same envelope under the same idempotency key and must not diverge in
meaning: a result is written once, a re-run of the same inputs is a duplicate, and a re-run after the
prompt, codebook or model changed is a new result. That is why the key is computed from the envelope
and carried into both stores rather than derived from a timestamp.

Strategy rows live beside the core corpus, never inside it: nothing here writes to
``{project}__analysis_results`` or to a canonical record, so a strategy failure cannot damage an
analysis that already finished.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Protocol

from .contract import StrategyResultEnvelope


class StrategyStore(Protocol):
    """The small surface the runner needs; both backends implement exactly this."""

    def save(self, envelope: StrategyResultEnvelope) -> bool: ...

    def close(self) -> None: ...


def _document(envelope: StrategyResultEnvelope) -> dict[str, Any]:
    document = envelope.model_dump(mode="json")
    document["idempotency_key"] = envelope.idempotency_key()
    return document


class MongoStrategyStore:
    """Distributed profile: one project-scoped collection with a unique idempotency index."""

    def __init__(self, *, uri: str, database: str, collection: str) -> None:
        from pymongo import MongoClient

        self.client = MongoClient(uri, serverSelectionTimeoutMS=10_000)
        self.database = self.client[database]
        self.collection = self.database[collection]
        self.collection.create_index(
            [("project_id", 1), ("strategy", 1), ("idempotency_key", 1)],
            unique=True,
            name="strategy_result_idempotency",
        )
        self.collection.create_index(
            [("project_id", 1), ("strategy", 1), ("source_id", 1)],
            name="strategy_result_source",
        )

    def save(self, envelope: StrategyResultEnvelope) -> bool:
        """Insert if new; return ``False`` when this exact result is already stored."""
        from pymongo.errors import DuplicateKeyError

        try:
            self.collection.insert_one(_document(envelope))
            return True
        except DuplicateKeyError:
            return False

    def close(self) -> None:
        self.client.close()


class SqliteStrategyStore:
    """Local/fallback profile with the same semantics, in one file."""

    def __init__(self, *, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS strategy_results (
                idempotency_key TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                strategy TEXT NOT NULL,
                source_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )"""
        )
        self.connection.commit()

    def save(self, envelope: StrategyResultEnvelope) -> bool:
        document = _document(envelope)
        try:
            self.connection.execute(
                "INSERT INTO strategy_results "
                "(idempotency_key, project_id, strategy, source_id, status, created_at, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    document["idempotency_key"],
                    document["project_id"],
                    document["strategy"],
                    document["source_id"],
                    document["status"],
                    document["created_at"],
                    json.dumps(document, ensure_ascii=False, sort_keys=True),
                ),
            )
            self.connection.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def read(self) -> list[dict[str, Any]]:
        """Every stored envelope, for the CSV export and for a restore check."""
        return [
            json.loads(payload)
            for (payload,) in self.connection.execute(
                "SELECT payload_json FROM strategy_results ORDER BY created_at"
            )
        ]

    def close(self) -> None:
        self.connection.close()


def open_store(settings: Any) -> StrategyStore:
    """Build the store the settings name. MongoDB needs a URI; nothing is guessed from a hostname."""
    import os

    storage = settings.storage
    collection = storage.collection_name(project_id=settings.project_id)
    if storage.backend == "sqlite":
        return SqliteStrategyStore(path=settings.resolve_path(storage.sqlite_path))
    uri = os.getenv("LACLAUGPT_MONGODB_URI") or os.getenv("LACLAUGPT_MONGO_URI") or ""
    if not uri:
        raise ValueError(
            "storage.backend=mongo requires LACLAUGPT_MONGODB_URI (use backend=sqlite offline)"
        )
    database = storage.database or os.getenv("LACLAUGPT_MONGODB_DATABASE") or "laclaugpt"
    return MongoStrategyStore(uri=uri, database=database, collection=collection)


def export_csv(path: str | Path, documents: Iterable[Mapping[str, Any]]) -> int:
    """Flatten envelopes to CSV for review in a spreadsheet; structured output stays JSON.

    One row per result with the identity/provenance columns a reviewer sorts by, and the validated
    output as JSON in a single cell. Nothing is reinterpreted here: a CSV is a view, not a schema.
    """
    columns = (
        "source_id",
        "project_id",
        "strategy",
        "strategy_version",
        "status",
        "created_at",
        "model_actual",
        "prompt_sha256",
        "codebook_sha256",
        "graph_rag_status",
        "review_status",
        "output_json",
    )
    rows: list[dict[str, Any]] = [
        {
            "source_id": document.get("source_id", ""),
            "project_id": document.get("project_id", ""),
            "strategy": document.get("strategy", ""),
            "strategy_version": document.get("strategy_version", ""),
            "status": document.get("status", ""),
            "created_at": document.get("created_at", ""),
            "model_actual": (document.get("model") or {}).get("actual_model", ""),
            "prompt_sha256": (document.get("prompt") or {}).get("sha256", ""),
            "codebook_sha256": (document.get("codebook") or {}).get("sha256", ""),
            "graph_rag_status": (document.get("graph_context") or {}).get("status", ""),
            "review_status": (document.get("review") or {}).get("status", ""),
            "output_json": json.dumps(
                document.get("output") or {}, ensure_ascii=False, sort_keys=True
            ),
        }
        for document in documents
    ]
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns))
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)
