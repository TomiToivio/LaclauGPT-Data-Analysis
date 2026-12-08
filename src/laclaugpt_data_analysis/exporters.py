"""Deterministic serializers for canonical analysis records and researcher bundles."""
from __future__ import annotations

import csv
import json
import re
from collections.abc import Iterable
from pathlib import Path

from .ai26_arena_boundary import public_projection
from .canonical import CanonicalRecord
from .interchange import record_to_flat_row, write_jsonl
from .multimodal.evidence import MultimodalEvidenceBundle
from .research_record import ensure_research_layers


def write_multimodal_jsonl(records: Iterable[MultimodalEvidenceBundle], path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for record in sorted(records, key=lambda item: item.document_id):
            handle.write(record.model_dump_json())
            handle.write("\n")


def write_multimodal_csv(records: Iterable[MultimodalEvidenceBundle], path: str | Path) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "document_id",
        "source_uri",
        "transcript_segments",
        "ocr_observations",
        "visual_observations",
        "missing_modalities",
        "metadata_json",
    ]
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in sorted(records, key=lambda item: item.document_id):
            writer.writerow(
                {
                    "document_id": record.document_id,
                    "source_uri": record.source_uri or "",
                    "transcript_segments": len(record.transcript),
                    "ocr_observations": len(record.ocr),
                    "visual_observations": len(record.visuals),
                    "missing_modalities": ",".join(sorted(set(record.missing_modalities))),
                    "metadata_json": json.dumps(record.metadata, ensure_ascii=False, sort_keys=True),
                }
            )


def _safe_report_name(source_url: str, index: int) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", source_url).strip("_")
    return f"{index:06d}_{slug[:120] or 'record'}.md"


def write_human_reports(
    records: Iterable[CanonicalRecord],
    directory: str | Path,
) -> list[Path]:
    """Write one complete human-readable Markdown report per canonical record."""
    destination = Path(directory)
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for index, record in enumerate(records, start=1):
        ensure_research_layers(record)
        path = destination / _safe_report_name(record.source_url, index)
        path.write_text(record.human_readable.markdown, encoding="utf-8")
        written.append(path)
    return written



# Python's default csv.reader refuses a field longer than 131072 characters.
# Keep well below that threshold, even after CSV quoting. This is a bounded
# researcher VIEW: the paired canonical JSONL remains complete and lossless.
RESEARCH_CSV_CELL_LIMIT = 100_000


def _bounded_csv_cell(value: str, *, column: str) -> str:
    """Represent oversize values explicitly rather than silently cutting JSON."""
    if len(value) <= RESEARCH_CSV_CELL_LIMIT:
        return value
    if column in {
        "source", "content", "intermediate", "evidence", "analysis",
        "human_readable", "provenance", "review", "legacy",
        "source_native_ids", "raw_capture",
    }:
        return json.dumps({
            "_csv_view_truncated": True,
            "column": column,
            "original_characters": len(value),
            "complete_record": "paired canonical JSONL (match by source_url)",
        }, sort_keys=True)
    suffix = f" [TRUNCATED IN RESEARCH CSV: original {len(value)} characters; full value in paired canonical JSONL]"
    return value[: RESEARCH_CSV_CELL_LIMIT - len(suffix)] + suffix


def _write_research_csv(records: list[CanonicalRecord], path: Path) -> None:
    """Write an importable, bounded projection; never modify canonical records."""
    from .interchange import NESTED_COLUMNS
    from .research_record import LEGACY_RESEARCH_COLUMNS

    fields = ["schema_version", "source_url", *NESTED_COLUMNS, *LEGACY_RESEARCH_COLUMNS]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = record_to_flat_row(record)
            writer.writerow({key: _bounded_csv_cell(row[key], column=key) for key in fields})


def write_public_projection_jsonl(
    records: Iterable[CanonicalRecord | dict],
    path: str | Path,
) -> int:
    """Write the public, aggregate-safe view used outside the restricted store.

    This is deliberately separate from :func:`write_research_bundle`: the
    researcher bundle keeps canonical identity and evidence, while this writer
    calls :func:`ai26_arena_boundary.public_projection` for every row.  It
    returns the number of rows written so a caller can compare it with the
    restricted input count and surface a mismatch.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(public_projection(record), ensure_ascii=False, sort_keys=True))
            handle.write("\n")
            count += 1
    return count


def _require_distinct_bundle_identities(records: list[CanonicalRecord]) -> None:
    """Refuse export before writing anything when identities are not distinct."""
    identities = [item.source_url.strip() for item in records]
    if any(not source_url for source_url in identities) or len(set(identities)) != len(identities):
        raise ValueError("bundle contains missing or duplicate source identities")

def write_research_bundle(
    records: Iterable[CanonicalRecord],
    output_root: str | Path,
    *,
    stem: str = "analysis",
) -> dict[str, Path | list[Path]]:
    """Emit canonical JSONL, wide legacy-compatible CSV and Markdown reports together.

    Materializing once is intentional: every representation is generated from the same
    synchronized record objects, preventing the CSV/dashboard view from drifting away
    from the canonical JSON/DB representation.
    """
    items = [ensure_research_layers(record) for record in records]
    _require_distinct_bundle_identities(items)
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    jsonl_path = root / f"{stem}.jsonl"
    csv_path = root / f"{stem}_researchers.csv"
    reports_dir = root / f"{stem}_reports"
    write_jsonl(jsonl_path, items)
    _write_research_csv(items, csv_path)
    reports = write_human_reports(items, reports_dir)
    return {
        "jsonl": jsonl_path,
        "csv": csv_path,
        "reports": reports,
    }
