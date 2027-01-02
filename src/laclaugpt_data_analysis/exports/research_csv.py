"""Build a bounded spreadsheet view paired with the full canonical JSONL."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from ..canonical import CanonicalRecord
from ..interchange import record_to_flat_row

# Python's default csv.reader refuses a field longer than 131072 characters.
# Keep well below that threshold, even after CSV quoting. This is a bounded
# researcher VIEW: the paired canonical JSONL remains complete and lossless.
RESEARCH_CSV_CELL_LIMIT = 100_000


def _bounded_csv_cell(value: str, *, column: str) -> str:
    """Represent oversize values explicitly rather than silently cutting JSON."""
    if len(value) <= RESEARCH_CSV_CELL_LIMIT:
        return value
    if column in {
        "source",
        "content",
        "intermediate",
        "evidence",
        "analysis",
        "human_readable",
        "provenance",
        "review",
        "legacy",
        "source_native_ids",
        "raw_capture",
    }:
        return json.dumps(
            {
                "_csv_view_truncated": True,
                "column": column,
                "original_characters": len(value),
                "complete_record": "paired canonical JSONL (match by source_url)",
            },
            sort_keys=True,
        )
    suffix = f" [TRUNCATED IN RESEARCH CSV: original {len(value)} characters; full value in paired canonical JSONL]"
    return value[: RESEARCH_CSV_CELL_LIMIT - len(suffix)] + suffix


def _write_research_csv(records: list[CanonicalRecord], path: Path) -> None:
    """Write an importable, bounded projection; never modify canonical records."""
    from ..interchange import NESTED_COLUMNS
    from ..research_record import LEGACY_RESEARCH_COLUMNS

    fields = ["schema_version", "source_url", *NESTED_COLUMNS, *LEGACY_RESEARCH_COLUMNS]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = record_to_flat_row(record)
            writer.writerow({key: _bounded_csv_cell(row[key], column=key) for key in fields})
