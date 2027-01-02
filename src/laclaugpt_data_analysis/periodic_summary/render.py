"""Markdown rendering of periodic discourse summaries."""

from __future__ import annotations

import json

from .models import PeriodicDiscourseSummary, TrendMetric


def _format_metric(items: list[TrendMetric], limit: int = 12) -> str:
    if not items:
        return "- (none supported in this window)"
    lines = []
    for item in items[:limit]:
        delta = "" if item.delta is None else f", delta {item.delta:+d}"
        lines.append(
            f"- **{item.label}**: {item.document_frequency} documents "
            f"({item.normalized_frequency:.1%}{delta})"
        )
    return "\n".join(lines)


def render_markdown(summary: PeriodicDiscourseSummary) -> str:
    stats = summary.statistics
    changed = []
    for category in ("new", "increasing", "decreasing", "disappearing", "frontier_shift"):
        values = stats.change_categories.get(category, [])
        if values:
            changed.append(f"- **{category}**: {', '.join(values[:10])}")
    relations = [
        f"- {item.relation_type}: **{item.source} -> {item.target}** "
        f"(n={item.count}{', delta ' + format(item.delta, '+d') if item.delta is not None else ''})"
        for item in stats.relations[:15]
    ] or ["- (none represented in canonical relation data)"]
    lines = [
        f"# Discourse and ideology summary - {summary.project_id} - {summary.window_start.date().isoformat()}",
        "",
        "## Executive summary",
        *(
            changed
            or ["- No comparison signal is available or the measured aggregates are stable."]
        ),
        "",
        "## Emerging and declining signifiers",
        _format_metric(stats.signifiers),
        "",
        "## Formations",
        _format_metric(stats.formations),
        "",
        "## Topics / themes",
        _format_metric(stats.topics),
        _format_metric(stats.themes),
        "",
        "## Collective identities and political frontiers",
        "### Us",
        _format_metric(stats.us, 8),
        "### Them",
        _format_metric(stats.them, 8),
        "### Frontiers",
        _format_metric(stats.frontiers, 8),
        "",
        "## Affects",
        _format_metric(stats.affects, 8),
        "",
        "## Relations / articulations",
        *relations,
        "",
        "## Coverage",
        f"- Records: {stats.coverage.record_count}",
        f"- Failed/incomplete: {stats.coverage.failed_or_incomplete}",
        f"- Distinct authors: {stats.coverage.distinct_authors}",
        f"- Sources/platforms: {json.dumps(stats.coverage.source_distribution, ensure_ascii=False, sort_keys=True)}",
        f"- Languages: {json.dumps(stats.coverage.language_distribution, ensure_ascii=False, sort_keys=True)}",
        "",
        "## Comparison and safeguards",
        *(changed or ["- No compatible previous summary was supplied."]),
        "- Previous summaries are context only, not evidence for this period.",
        "- Frequency is not hegemony; co-occurrence is not articulation; community structure is not ideological formation.",
        "- Negative sentiment is not an antagonistic frontier; sentiment/emotion is not affective investment; topic is not discourse/frame/ideology by default.",
        "",
        "## Provenance",
        f"- Window: {summary.window_start.isoformat()} to {summary.window_end.isoformat()}",
        f"- Scope: {summary.scope.key}",
        f"- Previous summaries: {', '.join(summary.previous_summary_ids) or '(none)'}",
    ]
    return "\n".join(lines)
