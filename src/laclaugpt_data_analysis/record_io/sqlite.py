"""Store one current record per source URL. Repeated observations replace earlier ones."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

from ..canonical import CanonicalRecord
from ..research_record import ensure_research_layers
from .json_lines import record_from_json, record_to_json


def write_sqlite(path: str | Path, records: Iterable[CanonicalRecord]) -> None:
    """Persist complete canonical JSON keyed by source_url, never backend identity."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for record in records:
        ensure_research_layers(record)
        rows.append((record.source_url, record.schema_version, record_to_json(record)))
    # The transaction commits or rolls back on exit. Closing the connection
    # separately releases the file even when an insert fails.
    with closing(sqlite3.connect(destination)) as connection, connection:
        connection.execute(
            """CREATE TABLE IF NOT EXISTS canonical_records (
                source_url TEXT PRIMARY KEY,
                schema_version TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )"""
        )
        connection.executemany(
            """INSERT INTO canonical_records(source_url, schema_version, payload_json)
               VALUES (?, ?, ?)
               ON CONFLICT(source_url) DO UPDATE SET
                 schema_version=excluded.schema_version,
                 payload_json=excluded.payload_json""",
            rows,
        )


def read_sqlite(path: str | Path) -> list[CanonicalRecord]:
    """Return records sorted by URL, or an empty list for a missing store."""
    source = Path(path)
    if not source.exists():
        return []
    with closing(sqlite3.connect(source)) as connection:
        try:
            rows = connection.execute(
                "SELECT payload_json FROM canonical_records ORDER BY source_url"
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    return [record_from_json(payload) for (payload,) in rows]
