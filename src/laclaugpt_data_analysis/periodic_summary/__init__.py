"""Periodic discourse summaries over canonical analysis records.

Deterministic aggregation is authoritative; optional LLM synthesis only turns already-computed
aggregates into researcher-facing prose. Implementations live in the sibling modules (models,
repository, aggregate, render, context, narrative, cli); this package re-exports the surface the
old single module exposed so existing imports keep working.
"""

from __future__ import annotations

from .aggregate import (
    _aggregate_records,
    _bounded_append,
    _changes,
    _ensure_aware,
    _item_label,
    _labels,
    _metadata_value,
    _previous_counts,
    _previous_relation_counts,
    _statistics_field,
    _summary_id,
    _topic_items,
    _topic_labels,
    build_periodic_summary,
    corpus_windows,
    floor_window,
    grouped_summaries,
    latest_completed_window,
    record_matches_scope,
    record_timestamp,
)
from .cli import (
    _load_jsonl,
    _load_summaries,
    _write_jsonl,
    main,
)
from .context import (
    inject_summary_context,
    summary_context_item,
)
from .models import (
    DEFAULT_INTERVAL,
    REPORT_GENERATOR_VERSION,
    SUMMARY_SCHEMA_VERSION,
    CoverageStatistics,
    NarrativeProposal,
    PeriodicDiscourseSummary,
    PeriodicSummaryLimits,
    PeriodicSummaryStatistics,
    RelationMetric,
    SummaryScope,
    TrendMetric,
)
from .narrative import (
    synthesize_narrative,
)
from .render import (
    _format_metric,
    render_markdown,
)
from .repository import (
    PeriodicSummaryRepository,
)

__all__ = [
    "CoverageStatistics",
    "DEFAULT_INTERVAL",
    "NarrativeProposal",
    "PeriodicDiscourseSummary",
    "PeriodicSummaryLimits",
    "PeriodicSummaryRepository",
    "PeriodicSummaryStatistics",
    "REPORT_GENERATOR_VERSION",
    "RelationMetric",
    "SUMMARY_SCHEMA_VERSION",
    "SummaryScope",
    "TrendMetric",
    "_aggregate_records",
    "_bounded_append",
    "_changes",
    "_ensure_aware",
    "_format_metric",
    "_item_label",
    "_labels",
    "_load_jsonl",
    "_load_summaries",
    "_metadata_value",
    "_previous_counts",
    "_previous_relation_counts",
    "_statistics_field",
    "_summary_id",
    "_topic_items",
    "_topic_labels",
    "_write_jsonl",
    "build_periodic_summary",
    "corpus_windows",
    "floor_window",
    "grouped_summaries",
    "inject_summary_context",
    "latest_completed_window",
    "main",
    "record_matches_scope",
    "record_timestamp",
    "render_markdown",
    "summary_context_item",
    "synthesize_narrative",
]
