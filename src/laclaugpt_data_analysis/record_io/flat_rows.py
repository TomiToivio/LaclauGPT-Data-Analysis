"""Map nested records to spreadsheet columns and recover records from current or historical rows."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from ..canonical import (
    SCHEMA_VERSION,
    CanonicalRecord,
)
from ..research_record import LEGACY_RESEARCH_COLUMNS, ensure_research_layers, legacy_projection
from ..schema_version import normalize_schema_version
from .legacy_rows import from_ep24_legacy
from .missing_values import _scalar

NESTED_COLUMNS = (
    "source_native_ids",
    "raw_capture",
    "source",
    "content",
    "intermediate",
    "evidence",
    "analysis",
    "human_readable",
    "provenance",
    "review",
    "legacy",
)


# Both CSV formats use the same base columns. Only the lossless format
# appends continuation columns for long values.
RECORD_COLUMNS = ("schema_version", "source_url", *NESTED_COLUMNS, *LEGACY_RESEARCH_COLUMNS)


def record_to_flat_row(record: CanonicalRecord) -> dict[str, str]:
    """Return nested canonical JSON plus a stable EP24-style wide projection."""
    ensure_research_layers(record)
    raw = record.canonical_dict()
    row: dict[str, str] = {
        "schema_version": record.schema_version,
        "source_url": record.source_url,
    }
    for key in NESTED_COLUMNS:
        row[key] = json.dumps(raw[key], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    projection = legacy_projection(record)
    for key in LEGACY_RESEARCH_COLUMNS:
        value = projection.get(key, "")
        if isinstance(value, dict | list | tuple):
            row[key] = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            row[key] = "" if value is None else str(value)
    return row


def record_from_flat_row(row: Mapping[str, Any]) -> CanonicalRecord:
    """Read nested JSON when present, falling back to historical wide rows."""
    if not _scalar(row.get("source")) and any(
        _scalar(row.get(key))
        for key in ("whisper_transcript", "summary_analysis", "frame_1", "ocr_1", "new_id")
    ):
        return from_ep24_legacy(row)

    payload: dict[str, Any] = {
        "schema_version": _scalar(row.get("schema_version")) or SCHEMA_VERSION,
        "source_url": _scalar(row.get("source_url")),
    }
    for key in NESTED_COLUMNS:
        value = row.get(key)
        payload[key] = _json_cell(value, [] if key in {"evidence", "provenance"} else {})
    record = normalize_schema_version(payload)
    # Preserve any wide aliases supplied by a researcher/export in addition to nested JSON.
    for key in LEGACY_RESEARCH_COLUMNS:
        if key in row and _scalar(row.get(key)):
            record.legacy.setdefault(key, row.get(key))
    return ensure_research_layers(record)


def _json_cell(value: Any, default: Any) -> Any:
    text = _scalar(value)
    if not text:
        return default
    return json.loads(text)
