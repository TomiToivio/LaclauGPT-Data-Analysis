"""Comparative deterministic summary tools for the optional Hermes analyst."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .periodic_summary import (
    SummaryScope,
    build_periodic_summary,
    record_matches_scope,
    record_timestamp,
)

FAMILIES = ("signifiers", "formations", "us", "them", "frontiers", "affects", "topics", "themes")


def daily_comparison(records, *, end: datetime, scope: SummaryScope | None = None, revisions=None):
    """Build comparable source-time windows without counting incomplete analyses.

    Caller supplies only authorized AI26 records from a consistent read.
    Historical windows reflect that snapshot, not historical as-of state.
    """
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("an explicit timezone-aware end is required")
    scope = scope or SummaryScope()
    end = end.astimezone(UTC)
    start = end - timedelta(days=1)
    by_url = {}
    for record in records:
        # Duplicate source identity is ambiguous rather than silently picking
        # an arbitrary variant and producing order-dependent counts.
        if record.source_url in by_url and record != by_url[record.source_url]:
            raise ValueError("conflicting canonical source versions")
        by_url[record.source_url] = record
    values = list(by_url.values())
    missing = sum(record_timestamp(r) is None for r in values)
    result = {}
    for label, lower, upper in [
        ("current", start, end),
        ("previous_day", start - timedelta(days=1), start),
        ("baseline_7d", start - timedelta(days=7), start),
        ("baseline_30d", start - timedelta(days=30), start),
    ]:
        selected = [r for r in values if record_timestamp(r) is not None
                    and lower <= record_timestamp(r) < upper
                    and record_matches_scope(r, scope)]
        analyzed = [r for r in selected if r.analysis.status == "analyzed"]
        summary = build_periodic_summary(
            analyzed, project_id="ai26", window_start=lower, window_end=upper,
            scope=scope, revisions=revisions,
        )
        result[label] = {
            "summary": summary.model_dump(mode="json"),
            "eligible_records": len(selected),
            "analyzed_denominator": len(analyzed),
            "failed_or_incomplete": len(selected) - len(analyzed),
            "helsinki_start": lower.astimezone(ZoneInfo("Europe/Helsinki")).isoformat(),
            "helsinki_end": upper.astimezone(ZoneInfo("Europe/Helsinki")).isoformat(),
        }
    return {
        "windows": result,
        "missing_source_timestamp": missing,
        "limitations": [
            "Source-time windows reconstructed from current authorized snapshot.",
            "Incomplete records excluded from analytical denominators.",
            "Coverage changes and sparse cells constrain comparison.",
            "Counts and shares are not evidence of hegemony.",
            "Step 0 exclusion counts and analysis-time watermark require separate operational inputs.",
        ],
    }
