"""Stage 1 worker routing and fenced leases for normalized input records.

This is execution infrastructure only. It never marks the Analysis module ready,
exports records, launches models or changes scientific results.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

PROJECTS = {"ai26", "fi27"}
PROFILES = {"laskin", "roihu"}
KINDS = {"video", "audio", "image", "pdf"}


def route(record: dict[str, Any]) -> str | None:
    """Fail closed on unknown or incomplete attachment metadata."""
    project = str(record.get("source_project", "")).lower()
    if project not in PROJECTS or not record.get("source_url"):
        return None
    attachments = record.get("attachments")
    if not isinstance(attachments, list):
        return None
    if any(
        not isinstance(item, dict)
        or item.get("type") not in KINDS
        or not isinstance(item.get("ref"), str)
        or not item["ref"].strip()
        for item in attachments
    ):
        return None
    if any(item["type"] == "video" for item in attachments):
        return "roihu"
    text = record.get("source_text")
    if attachments or (isinstance(text, str) and text.strip()):
        return "laskin"
    return None


def claim(
    collection: Any,
    record: dict[str, Any],
    profile: str,
    *,
    lease_seconds: int = 1800,
    max_attempts: int = 3,
    now: datetime | None = None,
) -> str | None:
    """Atomically claim an eligible record; expired leases may be reclaimed.

    Caller must use the authorized project-specific Analysis collection.
    The input snapshot is included in the filter so stale routing decisions
    cannot claim a record whose attachments changed. Mongo is authoritative;
    Redis notifications must not grant ownership.
    """
    if profile not in PROFILES or route(record) != profile:
        return None
    if not 1 <= lease_seconds <= 86400 or not 1 <= max_attempts <= 10:
        raise ValueError("invalid lease or retry limit")
    if "_id" not in record:
        raise ValueError("claim requires a persisted record")
    timestamp = now or datetime.now(timezone.utc)
    token = uuid4().hex
    query = {
        "_id": record["_id"],
        "source_project": record["source_project"],
        "source_url": record["source_url"],
        "attachments": record["attachments"],
        "source_text": record.get("source_text"),
        "source_processing_ready": False,
        "source_processing_exported": False,
        "$and": [
            {
                "$or": [
                    {"stage1_execution.attempts": {"$exists": False}},
                    {"stage1_execution.attempts": {"$lt": max_attempts}},
                ]
            },
            {
                "$or": [
                    {"stage1_execution.state": {"$exists": False}},
                    {"stage1_execution.state": "failed"},
                    {
                        "stage1_execution.state": "running",
                        "stage1_execution.expires_at": {"$lte": timestamp},
                    },
                ]
            },
        ],
    }
    result = collection.update_one(
        query,
        {
            "$set": {
                "stage1_execution.state": "running",
                "stage1_execution.profile": profile,
                "stage1_execution.token": token,
                "stage1_execution.expires_at": timestamp + timedelta(seconds=lease_seconds),
                "stage1_execution.started_at": timestamp,
            },
            "$inc": {"stage1_execution.attempts": 1},
        },
    )
    return token if result.modified_count == 1 else None


def finish(
    collection: Any,
    record_id: Any,
    token: str,
    *,
    result: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> bool:
    """Fenced Stage 1 completion/failure; stale workers cannot publish output.

    The caller validates the result before calling. A successful Stage 1 is
    not equivalent to completion of the entire Analysis module.
    """
    timestamp = now or datetime.now(timezone.utc)
    if result is not None and not result:
        raise ValueError("empty result")
    query = {
        "_id": record_id,
        "stage1_execution.token": token,
        "stage1_execution.state": "running",
        "stage1_execution.expires_at": {"$gt": timestamp},
        "source_processing_ready": False,
        "source_processing_exported": False,
    }
    values: dict[str, Any] = {
        "stage1_execution.state": "complete" if result is not None else "failed",
        "stage1_execution.finished_at": timestamp,
    }
    if result is not None:
        values["analysis_results.multimodality"] = result
    updated = collection.update_one(
        query,
        {
            "$set": values,
            "$unset": {
                "stage1_execution.token": "",
                "stage1_execution.expires_at": "",
            },
        },
    )
    return updated.modified_count == 1
