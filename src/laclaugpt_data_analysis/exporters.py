"""Coordinate the research bundle and preserve the original writer imports."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .canonical import CanonicalRecord
from .exports.media_csv import write_multimodal_csv as write_multimodal_csv
from .exports.media_jsonl import write_multimodal_jsonl as write_multimodal_jsonl
from .exports.public_jsonl import write_public_projection_jsonl as write_public_projection_jsonl
from .exports.reports import _safe_report_name as _safe_report_name
from .exports.reports import write_human_reports as write_human_reports
from .exports.research_csv import RESEARCH_CSV_CELL_LIMIT as RESEARCH_CSV_CELL_LIMIT
from .exports.research_csv import _bounded_csv_cell as _bounded_csv_cell
from .exports.research_csv import _write_research_csv as _write_research_csv
from .interchange import write_jsonl
from .research_record import ensure_research_layers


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
