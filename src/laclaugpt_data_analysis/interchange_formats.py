"""File formats for the canonical research record: JSONL, CSV, SQLite (issue #1005).

This module is the *containers*: how a record becomes a line of JSONL, a wide CSV
row, or a row in SQLite, and how each is read back. Source-specific conversions
(Mongo documents, Collection payloads, EP24 legacy rows) live in
``interchange_adapters``; the public names are re-exported by ``interchange``.
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .canonical import CanonicalRecord
from .research_record import LEGACY_RESEARCH_COLUMNS, ensure_research_layers, legacy_projection
from .schema_version import normalize_schema_version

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


def record_to_json(record: CanonicalRecord) -> str:
    ensure_research_layers(record)
    return json.dumps(record.canonical_dict(), ensure_ascii=False, sort_keys=True)


def record_from_json(payload: str) -> CanonicalRecord:
    return normalize_schema_version(json.loads(payload))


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


def write_jsonl(path: str | Path, records: Iterable[CanonicalRecord]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(record_to_json(record) + "\n")


def read_jsonl(path: str | Path) -> list[CanonicalRecord]:
    source = Path(path)
    if not source.exists():
        return []
    return [
        record_from_json(line) for line in source.read_text(encoding="utf-8").splitlines() if line
    ]


#: stdlib ``csv`` refuses a field longer than 131,072 characters unless the caller raises the limit,
#: and spreadsheet importers are typically stricter. A researcher bundle carries whole transcripts, so a
#: long value is written as numbered continuation columns instead of one oversized field (#488).
CSV_CELL_LIMIT = 90_000
CSV_PART_SEPARATOR = "__part"


def _split_long_values(
    rows: list[dict[str, Any]], fields: list[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Fold over-long cell values into ``<field>, <field>__part2, ...`` and return the extra column names."""
    extra: list[str] = []
    split: list[dict[str, Any]] = []
    for row in rows:
        out = dict(row)
        for field in fields:
            value = out.get(field)
            if not isinstance(value, str) or len(value) <= CSV_CELL_LIMIT:
                continue
            parts = [value[i : i + CSV_CELL_LIMIT] for i in range(0, len(value), CSV_CELL_LIMIT)]
            out[field] = parts[0]
            for number, part in enumerate(parts[1:], start=2):
                key = f"{field}{CSV_PART_SEPARATOR}{number}"
                out[key] = part
                if key not in extra:
                    extra.append(key)
        split.append(out)
    return split, extra


def _rejoin_long_values(row: Mapping[str, Any]) -> dict[str, Any]:
    """Rebuild a value that was split across continuation columns."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        if CSV_PART_SEPARATOR not in key:
            out[key] = value
    for key in list(out):
        number = 2
        while (part_key := f"{key}{CSV_PART_SEPARATOR}{number}") in row:
            out[key] = f"{out[key]}{row[part_key]}"
            number += 1
    return out


def write_csv(path: str | Path, records: Iterable[CanonicalRecord]) -> None:
    """Write the canonical record and old-dashboard-compatible columns side by side."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = [record_to_flat_row(record) for record in records]
    fields = ["schema_version", "source_url", *NESTED_COLUMNS, *LEGACY_RESEARCH_COLUMNS]
    rows, extra = _split_long_values(rows, fields)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*fields, *extra])
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: str | Path) -> list[CanonicalRecord]:
    # A flat row may be a legacy EP24 row, which the adapter module owns; the
    # import is local so the two modules do not import each other at load time.
    from .interchange_adapters import record_from_flat_row

    source = Path(path)
    if not source.exists():
        return []
    with source.open("r", encoding="utf-8", newline="") as handle:
        return [record_from_flat_row(_rejoin_long_values(row)) for row in csv.DictReader(handle)]


def write_sqlite(path: str | Path, records: Iterable[CanonicalRecord]) -> None:
    """Persist complete canonical JSON keyed by source_url, never backend identity."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for record in records:
        ensure_research_layers(record)
        rows.append((record.source_url, record.schema_version, record_to_json(record)))
    with sqlite3.connect(destination) as connection:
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
        connection.commit()


def read_sqlite(path: str | Path) -> list[CanonicalRecord]:
    """Load all CanonicalRecords stored in a SQLite JSONL table."""
    source = Path(path)
    if not source.exists():
        return []
    with sqlite3.connect(source) as connection:
        try:
            rows = connection.execute(
                "SELECT payload_json FROM canonical_records ORDER BY source_url"
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    return [record_from_json(payload) for (payload,) in rows]


def _scalar(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none"} else text


def _none_if_blank(value: Any) -> str | None:
    return _scalar(value) or None


def _json_cell(value: Any, default: Any) -> Any:
    text = _scalar(value)
    if not text:
        return default
    return json.loads(text)
