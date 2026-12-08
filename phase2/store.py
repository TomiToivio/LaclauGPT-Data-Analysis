"""MongoDB persistence for Phase 2 documents (#802).

One interpretation is one document, identified by ``analysis_id`` — the hash of project, source,
prompt version and model. Re-running the same interpretation replaces it; changing the model or
the prompt version creates a new document beside it, because a different model's reading is a
different reading and must not overwrite the earlier one.

The collection is expected to be ``phase2__analyses`` inside the study database. This module takes
a pymongo ``Collection`` (or anything with the same two methods) so it can be tested without a
server.
"""

from __future__ import annotations

from typing import Any, Protocol

INDEX_NAME = "analysis_id_unique"


class Collection(Protocol):
    def update_one(
        self, filter: dict[str, Any], update: dict[str, Any], upsert: bool = ...
    ) -> Any: ...

    def find_one(self, filter: dict[str, Any]) -> dict[str, Any] | None: ...


def ensure_indexes(collection: Any) -> list[str]:
    """Create the identity index once. Safe to call on every start."""
    created: list[str] = []
    try:
        collection.create_index([("analysis_id", 1)], unique=True, name=INDEX_NAME)
        created.append(INDEX_NAME)
    except Exception:  # noqa: BLE001 - an existing index raises in some drivers
        pass
    for field, name in (
        (("project_id", 1), "project_id_1"),
        (("source_id", 1), "source_id_1"),
        (("created_at", -1), "created_at_-1"),
    ):
        try:
            collection.create_index([field], name=name)
            created.append(name)
        except Exception:  # noqa: BLE001
            pass
    return created


def upsert_document(collection: Collection, document: dict[str, Any]) -> dict[str, Any]:
    """Replace the document with the same identity, keeping its first ``created_at``.

    The returned summary is what the caller logs: inserted or replaced, and the identity used.
    """
    identity = document["analysis_id"]
    payload = {k: v for k, v in document.items() if k not in {"created_at"}}
    update = {
        "$set": payload,
        "$setOnInsert": {
            "created_at": document["created_at"],
            "first_seen_at": document["created_at"],
        },
        "$currentDate": {"updated_at": True},
    }
    result = collection.update_one({"analysis_id": identity}, update, upsert=True)
    inserted = bool(getattr(result, "upserted_id", None)) or bool(
        getattr(result, "upserted_count", 0)
    )
    matched = getattr(result, "matched_count", None)
    return {"analysis_id": identity, "inserted": inserted, "matched": matched}


def get_document(collection: Collection, identity: str) -> dict[str, Any] | None:
    return collection.find_one({"analysis_id": identity})


def count_documents(collection: Any, query: dict[str, Any] | None = None) -> int:
    return int(collection.count_documents(query or {}))
