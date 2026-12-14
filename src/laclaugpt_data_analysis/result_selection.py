"""Canonical read-side selection of one current analysis result per source (#757).

The result store appends a re-analysis under a new idempotency key when generation settings
change. That is useful history, but a result row is not a document. Every aggregate that reads
raw rows therefore overstates its denominator. This module defines the one selection policy
used by readers: the newest row per ``source_url``, with a deterministic tie-break and explicit
selection metadata. It is read-only; nothing here rewrites a stored row.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

SELECTION_POLICY = "newest_per_source_url"
SELECTION_TS = "_selection_ts"


def normalize_timestamp(value: Any) -> datetime | None:
    """Return a timezone-aware timestamp for BSON dates, epoch seconds/milliseconds or ISO text."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        number = float(value)
        if number <= 0:
            return None
        # #504: result rows written before the fix carry epoch seconds. A millisecond value is
        # distinguishable by magnitude and is accepted so a bad producer cannot win by looking newer.
        if abs(number) > 100_000_000_000:
            number /= 1000
        try:
            return datetime.fromtimestamp(number, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def _object_id_time(value: Any) -> datetime | None:
    """Best-effort insertion time for an ObjectId, without requiring bson at import time."""
    generated = getattr(value, "generation_time", None)
    if isinstance(generated, datetime):
        return generated if generated.tzinfo else generated.replace(tzinfo=UTC)
    return None


def _row_sort_key(row: Mapping[str, Any]) -> tuple[datetime, str]:
    timestamp = normalize_timestamp(row.get("created_at")) or _object_id_time(row.get("_id"))
    # Rows with no usable time sort last rather than winning by accident. The id is a stable
    # tie-break: ObjectId hex is chronological, and synthetic/fake ids remain deterministic.
    return (timestamp or datetime.min.replace(tzinfo=UTC), str(row.get("_id") or ""))


def _mongo_timestamp_expression(field: str) -> dict[str, Any]:
    """Mongo expression converting BSON dates, epoch numbers and ISO strings to a date.

    ``$toDate`` on a numeric epoch interprets milliseconds. Result rows use seconds before #504,
    so the magnitude branch is required; ``$convert`` keeps one malformed row from aborting the
    whole aggregation by falling back to the ObjectId insertion time.
    """
    field_ref = f"${field}"
    numeric = {
        "$cond": [
            {"$gt": [field_ref, 100_000_000_000]},
            field_ref,
            {"$multiply": [field_ref, 1000]},
        ]
    }
    return {
        "$convert": {
            "input": {
                "$switch": {
                    "branches": [
                        {"case": {"$eq": [{"$type": field_ref}, "date"]}, "then": field_ref},
                        {
                            "case": {"$in": [{"$type": field_ref}, ["double", "int", "long"]]},
                            "then": numeric,
                        },
                        {"case": {"$eq": [{"$type": field_ref}, "string"]}, "then": field_ref},
                    ],
                    "default": "$_id",
                }
            },
            "to": "date",
            "onError": {"$toDate": "$_id"},
            "onNull": {"$toDate": "$_id"},
        }
    }


def _pipeline(
    *,
    project_id: str,
    run_id: str | None,
    source_urls: Sequence[str] | None,
    since: datetime | None,
    until: datetime | None,
    limit: int | None,
    projection: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    match: dict[str, Any] = {"project_id": project_id}
    if run_id:
        match["run_id"] = run_id
    if source_urls:
        match["source_url"] = {"$in": list(source_urls)}
    pipeline: list[dict[str, Any]] = [{"$match": match}]
    if projection:
        fields = dict(projection)
        # These fields are needed by the selector itself, not by the caller.
        fields.setdefault("source_url", 1)
        fields.setdefault("created_at", 1)
        fields.setdefault("_id", 1)
        pipeline.append({"$project": fields})
    pipeline.append({"$addFields": {SELECTION_TS: _mongo_timestamp_expression("created_at")}})
    if since or until:
        window: dict[str, Any] = {}
        if since:
            window["$gte"] = since
        if until:
            window["$lt"] = until
        pipeline.append({"$match": {SELECTION_TS: window}})
    pipeline.extend(
        [
            {"$sort": {SELECTION_TS: -1, "_id": -1}},
            {
                "$group": {
                    "_id": "$source_url",
                    "count": {"$sum": 1},
                    "doc": {"$first": "$$ROOT"},
                }
            },
            {
                "$replaceRoot": {
                    "newRoot": {
                        "$mergeObjects": [
                            "$doc",
                            {
                                "selection": {
                                    "policy": SELECTION_POLICY,
                                    "is_current": True,
                                    "superseded_count": {"$subtract": ["$count", 1]},
                                    "selected_by": "created_at_then_id",
                                }
                            },
                        ]
                    }
                }
            },
            {"$sort": {"source_url": 1}},
        ]
    )
    if limit:
        pipeline.append({"$limit": limit})
    return pipeline


def _source_url(row: Mapping[str, Any]) -> str:
    value = row.get("source_url")
    if not value:
        result = row.get("result")
        if isinstance(result, Mapping):
            value = result.get("source_url")
    return str(value or "").strip()


def _choose_current(
    rows: Iterable[Mapping[str, Any]], *, require_source_url: bool = True
) -> list[dict[str, Any]]:
    """Apply the same policy in Python.

    The aggregation already returns one row per source. Re-applying the rule here makes the
    selector correct against an in-memory/fake cursor too, and keeps the policy in one place
    instead of trusting the caller's pipeline shape.
    """
    newest: dict[str, Mapping[str, Any]] = {}
    counts: dict[str, int] = {}
    for row in rows:
        source = _source_url(row)
        if not source and require_source_url:
            raise ValueError("analysis result has missing source identity: canonical source_url")
        counts[source] = counts.get(source, 0) + 1
        selection = row.get("selection")
        if isinstance(selection, Mapping):
            # The server aggregation returns one row and carries the full count; a raw/fake
            # cursor returns every row, which the increment above already counts.
            hint = int(selection.get("superseded_count", 0)) + 1
            if hint > counts[source]:
                counts[source] = hint
        current = newest.get(source)
        if current is None or _row_sort_key(row) > _row_sort_key(current):
            newest[source] = row

    selected: list[dict[str, Any]] = []
    for source in sorted(newest):
        row = dict(newest[source])
        row["selection"] = {
            "policy": SELECTION_POLICY,
            "is_current": True,
            "superseded_count": max(counts[source] - 1, 0),
            "selected_by": "created_at_then_id",
        }
        selected.append(row)
    return selected


def select_current_results(
    collection: Any,
    *,
    project_id: str,
    run_id: str | None = None,
    source_urls: Sequence[str] | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int | None = None,
    projection: Mapping[str, Any] | None = None,
    require_source_url: bool = True,
) -> list[dict[str, Any]]:
    """Return one current result per ``source_url``; never write or mark stored rows.

    An explicitly empty ``source_urls`` scope returns no rows without querying storage.
    Only ``None`` means no source filter.

    ``since``/``until`` filter the *result* creation time. A report window over source dates
    must be applied after decoding the selected record; it is a different clock (#416).
    """
    if since and since.tzinfo is None:
        raise ValueError("since must be timezone-aware")
    if until and until.tzinfo is None:
        raise ValueError("until must be timezone-aware")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    if source_urls is not None and len(source_urls) == 0:
        return []
    pipeline = _pipeline(
        project_id=project_id,
        run_id=run_id,
        source_urls=source_urls,
        since=since,
        until=until,
        limit=limit,
        projection=projection,
    )
    rows = list(collection.aggregate(pipeline, allowDiskUse=True))
    return _choose_current(rows, require_source_url=require_source_url)
