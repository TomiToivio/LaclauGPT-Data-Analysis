"""Publish author-day revisions so that an older one cannot win (#594).

The builder used to read the stored version, add one, and write with an unconditional ``$set``::

    existing = find_one({"id": ...})
    payload["version"] = existing["version"] + 1
    update_one({"id": ...}, {"$set": payload})

Two builders that read the same revision both wrote ``N + 1`` — one silently discarding the other's work
— and a slow builder holding an older view could overwrite a newer document, leaving ``version`` moving
backwards. ``version`` and ``supersedes`` made history *readable*; nothing made the current revision
*current*.

These functions make the write a compare-and-set on ``(id, version)``. A writer that loses the race is
told it lost and does not clobber the winner. The caller keeps its own retry policy, because only it
knows whether re-reading and rebuilding is cheap.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Mapping

PublishStatus = Literal["inserted", "advanced", "unchanged", "superseded"]


@dataclass(frozen=True)
class Publish:
    """What happened when a revision was offered to the store."""

    status: PublishStatus
    version: int
    stored_version: int

    @property
    def written(self) -> bool:
        return self.status in {"inserted", "advanced"}


def _duplicate(exc: Exception) -> bool:
    """Recognise a unique-index collision without importing the driver.

    The collection is injected and this module stays importable without pymongo, so the check is on the
    exception's name rather than on ``pymongo.errors.DuplicateKeyError``.
    """
    return type(exc).__name__ in {"DuplicateKeyError", "BulkWriteError"}


def current_revision(collection, document_id: str) -> dict[str, Any] | None:
    """The stored current revision of one author-day, or ``None``."""
    return collection.find_one(
        {"id": document_id},
        {"version": 1, "payload_hash": 1, "content_hash": 1, "built_at": 1},
    )


def publish_revision(
    collection,
    payload: Mapping[str, Any],
    *,
    expected_version: int,
) -> Publish:
    """Write ``payload`` as the next revision, but only if the store is still at ``expected_version``.

    ``expected_version`` is what the caller read. Passing the version it read — rather than letting the
    store compute one — is what makes a concurrent second writer visible instead of lossy.
    """
    document = {**payload, "version": expected_version + 1}
    document_id = str(document["id"])

    if expected_version == 0:
        try:
            collection.insert_one(document)
        except Exception as exc:  # noqa: BLE001 - re-raised unless it is the duplicate we expect
            if not _duplicate(exc):
                raise
            # Another writer inserted first. That is a lost race, not an error.
            return _reconcile(collection, document)
        return Publish(
            status="inserted", version=document["version"], stored_version=document["version"]
        )

    result = collection.update_one(
        {"id": document_id, "version": expected_version},
        {"$set": dict(document)},
    )
    if getattr(result, "matched_count", 0) == 0:
        return _reconcile(collection, document)
    return Publish(
        status="advanced", version=document["version"], stored_version=document["version"]
    )


def _reconcile(collection, document: Mapping[str, Any]) -> Publish:
    """Decide what a writer that lost the race should report.

    ``unchanged`` when the winner stored exactly the same content — a re-run of the same posts is not
    contention, it is idempotence. ``superseded`` when the winner stored something else, in which case the
    caller must re-read before trying again rather than overwrite.
    """
    stored = current_revision(collection, str(document["id"])) or {}
    stored_version = int(stored.get("version", 0) or 0)
    same = bool(stored) and stored.get("payload_hash") == document.get("payload_hash")
    return Publish(
        status="unchanged" if same else "superseded",
        version=int(document["version"]),
        stored_version=stored_version,
    )
