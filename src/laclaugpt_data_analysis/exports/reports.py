"""Write one Markdown file per record in input order."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from ..canonical import CanonicalRecord
from ..research_record import ensure_research_layers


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
