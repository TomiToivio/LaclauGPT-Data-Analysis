"""Deterministic trend comparison for the AI26 Discourse Analyst (issue #602).

The analyst role is allowed to interpret; it is not allowed to invent magnitudes. Everything in this
module is arithmetic over already-stored periodic summaries, and its central job is the one the issue
insists on:

    **distinguish a change in the discourse from a change in collection coverage.**

If a label's share of records rises while the corpus shrank, it may be that the platform that used to
supply the other labels went quiet — a coverage artefact, not an ideological shift. So every comparison
here reports three things together: the raw change, the change in the denominator, and the change in the
composition of the sources that produced the denominator. When those move together the tool says
`coverage_confounded` and refuses to call it a trend.

Nothing in this module calls a model, reads the network, or writes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Sequence

#: A label needs this many observations on both sides before a share change is worth reporting.
MIN_SUPPORT = 5
#: Below this many records in either window, the comparison is reported as sparse rather than tested.
MIN_WINDOW_RECORDS = 20
#: A coverage shift larger than this fraction makes a share change uninterpretable on its own.
COVERAGE_SHIFT_LIMIT = 0.25
#: Composition shift (share of the largest source) that also confounds a comparison.
COMPOSITION_SHIFT_LIMIT = 0.15


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


@dataclass(frozen=True, slots=True)
class WindowStats:
    """The counted facts of one window, reduced to what a comparison needs."""

    window_start: datetime
    window_end: datetime
    record_count: int
    label_counts: dict[str, int]
    source_counts: dict[str, int]
    language_counts: dict[str, int] = field(default_factory=dict)
    late_arrivals: int = 0

    @property
    def days(self) -> float:
        """Return the window length in fractional days, floored to a tiny positive floor."""
        return max(
            (_aware(self.window_end) - _aware(self.window_start)).total_seconds() / 86_400, 1e-9
        )

    @property
    def per_day(self) -> float:
        """Return the record density (records-per-day) over the analysis window."""
        return self.record_count / self.days

    def share(self, label: str) -> float:
        """Return the proportion of records in this window that carry a specific label."""
        return self.label_counts.get(label, 0) / self.record_count if self.record_count else 0.0

    def top_source_share(self) -> float:
        """Return the share of records contributed by a single dominant source platform."""
        if not self.source_counts or not self.record_count:
            return 0.0
        return max(self.source_counts.values()) / self.record_count


@dataclass(frozen=True, slots=True)
class LabelTrend:
    """One label's trend statistics: count changes between two snapshot periods."""
    label: str
    current_count: int
    baseline_count: int
    current_share: float
    baseline_share: float
    share_change: float
    status: str  # rising | declining | stable | insufficient_support
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "current_count": self.current_count,
            "baseline_count": self.baseline_count,
            "current_share": round(self.current_share, 4),
            "baseline_share": round(self.baseline_share, 4),
            "share_change": round(self.share_change, 4),
            "status": self.status,
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class TrendComparison:
    """The whole comparison, including the reasons not to believe it."""

    current: WindowStats
    baseline: WindowStats
    labels: list[LabelTrend]
    coverage_change: float
    composition_change: float
    verdict: str
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Serialise the trend analysis for JSON output or API responses."""
        return {
            "verdict": self.verdict,
            "windows": {
                "current": {
                    "start": _aware(self.current.window_start).isoformat(),
                    "end": _aware(self.current.window_end).isoformat(),
                    "records": self.current.record_count,
                    "records_per_day": round(self.current.per_day, 2),
                },
                "baseline": {
                    "start": _aware(self.baseline.window_start).isoformat(),
                    "end": _aware(self.baseline.window_end).isoformat(),
                    "records": self.baseline.record_count,
                    "records_per_day": round(self.baseline.per_day, 2),
                },
            },
            "coverage": {
                "record_change": round(self.coverage_change, 4),
                "top_source_share_change": round(self.composition_change, 4),
                "current_top_source_share": round(self.current.top_source_share(), 4),
                "baseline_top_source_share": round(self.baseline.top_source_share(), 4),
            },
            "labels": [trend.to_dict() for trend in self.labels],
            "warnings": list(self.warnings),
            "counted_not_inferred": (
                "Counts and shares are deterministic. None of these numbers establishes hegemony, "
                "articulation, or membership in a formation."
            ),
        }


def compare_windows(
    *,
    current: WindowStats,
    baseline: WindowStats,
    labels: Sequence[str] | None = None,
    min_support: int = MIN_SUPPORT,
    min_window_records: int = MIN_WINDOW_RECORDS,
) -> TrendComparison:
    """Compare label shares between two windows, and say when the comparison cannot be trusted.

    The baseline must be a like-for-like window (the caller's job): the same scope, the same length in
    days, and immediately preceding the current window. A mismatch is a warning, not an exception —
    a researcher may deliberately compare odd windows, and the report should say so.
    """
    warnings: list[str] = []
    if current.days > baseline.days + 0.5:
        # A baseline shorter than the current window cannot cover it: that *is* a defect worth saying.
        warnings.append(
            f"the baseline ({baseline.days:.2f} days) is shorter than the current window "
            f"({current.days:.2f} days); it cannot represent the period being compared against"
        )
    if current.record_count < min_window_records or baseline.record_count < min_window_records:
        warnings.append(
            f"sparse window(s): {current.record_count} current vs {baseline.record_count} baseline "
            f"records (minimum {min_window_records}); shares are reported but not interpreted"
        )

    coverage_change = (
        (current.per_day - baseline.per_day) / baseline.per_day if baseline.per_day else 0.0
    )
    composition_change = current.top_source_share() - baseline.top_source_share()
    if abs(coverage_change) > COVERAGE_SHIFT_LIMIT:
        warnings.append(
            f"collection volume moved by {coverage_change:+.0%} per day; a share change may be a "
            "denominator artefact"
        )
    if abs(composition_change) > COMPOSITION_SHIFT_LIMIT:
        warnings.append(
            f"the largest source's share of records moved by {composition_change:+.0%}; the mix of "
            "what was collected changed, not necessarily what was said"
        )

    candidates = (
        list(labels)
        if labels is not None
        else sorted(set(current.label_counts) | set(baseline.label_counts))
    )
    trends: list[LabelTrend] = []
    for label in candidates:
        current_count = current.label_counts.get(label, 0)
        baseline_count = baseline.label_counts.get(label, 0)
        if current_count < min_support and baseline_count < min_support:
            trends.append(
                LabelTrend(
                    label=label,
                    current_count=current_count,
                    baseline_count=baseline_count,
                    current_share=current.share(label),
                    baseline_share=baseline.share(label),
                    share_change=current.share(label) - baseline.share(label),
                    status="insufficient_support",
                    note=f"fewer than {min_support} observations in both windows",
                )
            )
            continue
        current_share, baseline_share = current.share(label), baseline.share(label)
        change = current_share - baseline_share
        if abs(change) < 0.02:
            status = "stable"
        elif change > 0:
            status = "rising"
        else:
            status = "declining"
        trends.append(
            LabelTrend(
                label=label,
                current_count=current_count,
                baseline_count=baseline_count,
                current_share=current_share,
                baseline_share=baseline_share,
                share_change=change,
                status=status,
                note="" if status != "stable" else "change below the two-point reporting floor",
            )
        )

    confounded = (
        abs(coverage_change) > COVERAGE_SHIFT_LIMIT
        or abs(composition_change) > COMPOSITION_SHIFT_LIMIT
    )
    sparse = current.record_count < min_window_records or baseline.record_count < min_window_records
    if sparse:
        verdict = "sparse"
    elif confounded:
        verdict = "coverage_confounded"
    else:
        verdict = "comparable"

    if current.late_arrivals:
        warnings.append(
            f"{current.late_arrivals} record(s) arrived after this window's watermark; the current "
            "counts are a revision, not a final figure"
        )
    return TrendComparison(
        current=current,
        baseline=baseline,
        labels=trends,
        coverage_change=coverage_change,
        composition_change=composition_change,
        verdict=verdict,
        warnings=tuple(warnings),
    )


def stats_from_summary(
    summary: Mapping[str, Any], *, label_field: str = "signifiers"
) -> WindowStats:
    """Read a stored periodic summary (dict form) into the counted facts.

    `label_field` selects which metric list to trend: signifiers by default, but formations, topics,
    frontiers, affects or us/them are all the same shape.
    """
    statistics = summary.get("statistics") or {}
    coverage = statistics.get("coverage") or {}
    metrics = statistics.get(label_field) or []
    if not isinstance(metrics, list):
        raise ValueError(f"{label_field!r} is not a metric list in this summary")
    labels: dict[str, int] = {}
    for metric in metrics:
        if not isinstance(metric, Mapping):
            continue
        label = str(metric.get("label") or "").strip()
        if label:
            labels[label] = int(metric.get("count") or 0)
    return WindowStats(
        window_start=_parse(summary.get("window_start")),
        window_end=_parse(summary.get("window_end")),
        record_count=int(coverage.get("record_count") or 0),
        label_counts=labels,
        source_counts={
            str(k): int(v) for k, v in (coverage.get("source_distribution") or {}).items()
        },
        language_counts={
            str(k): int(v) for k, v in (coverage.get("language_distribution") or {}).items()
        },
    )


def _parse(value: Any) -> datetime:
    if isinstance(value, datetime):
        return _aware(value)
    if isinstance(value, str) and value:
        return _aware(datetime.fromisoformat(value.replace("Z", "+00:00")))
    raise ValueError("summary has no window timestamp")


def rolling_windows(
    summaries: Iterable[Mapping[str, Any]],
    *,
    window_days: int = 1,
    baseline_days: int = 7,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Split stored summaries into (current window, baseline summaries).

    The current window is the most recent ``window_days`` of summary coverage; the baseline is the
    ``baseline_days`` immediately before it. Selection is by window timestamps, never by list order, so
    a report cannot be built from summaries that arrive out of sequence — and nothing after the current
    window's end is ever included.
    """
    ordered = sorted(summaries, key=lambda item: _parse(item.get("window_end")))
    if not ordered:
        raise ValueError("no summaries to compare")
    last_end = _parse(ordered[-1].get("window_end"))
    current: list[dict[str, Any]] = []
    for summary in reversed(ordered):
        start = _parse(summary.get("window_start"))
        if (last_end - start).total_seconds() <= window_days * 86_400 + 1:
            current.append(summary)
        else:
            break
    if not current:
        current = [ordered[-1]]
    used = len(current)
    baseline = ordered[: max(0, len(ordered) - used)][-baseline_days:] if baseline_days else []
    return _merge_summaries(list(reversed(current))), baseline


def _merge_summaries(summaries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Combine consecutive daily summaries into one window without recounting anything.

    Counts are summed because the summaries are disjoint windows over the same corpus; the source and
    language distributions are summed for the same reason. This is arithmetic on stored figures, never
    a re-run of the analysis.
    """
    ordered = sorted(summaries, key=lambda item: _parse(item.get("window_start")))
    merged: dict[str, Any] = {
        "window_start": ordered[0].get("window_start"),
        "window_end": ordered[-1].get("window_end"),
        "statistics": {
            "coverage": {"record_count": 0, "source_distribution": {}, "language_distribution": {}},
            "signifiers": [],
            "formations": [],
        },
    }
    totals: dict[str, dict[str, int]] = {"signifiers": {}, "formations": {}}
    for summary in ordered:
        statistics = summary.get("statistics") or {}
        coverage = statistics.get("coverage") or {}
        merged["statistics"]["coverage"]["record_count"] += int(coverage.get("record_count") or 0)
        for field_name in ("source_distribution", "language_distribution"):
            target = merged["statistics"]["coverage"][field_name]
            for key, value in (coverage.get(field_name) or {}).items():
                target[str(key)] = target.get(str(key), 0) + int(value)
        for metric_field in ("signifiers", "formations"):
            for metric in statistics.get(metric_field) or []:
                label = str(metric.get("label") or "").strip()
                if label:
                    totals[metric_field][label] = totals[metric_field].get(label, 0) + int(
                        metric.get("count") or 0
                    )
    for metric_field, counts in totals.items():
        merged["statistics"][metric_field] = [
            {"label": label, "count": count} for label, count in sorted(counts.items())
        ]
    return merged


def merge_baseline(summaries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Fold the baseline summaries into one window, the same arithmetic as `_merge_summaries`."""
    if not summaries:
        raise ValueError("baseline is empty")
    return _merge_summaries(summaries)


def utc_window(start: datetime, end: datetime) -> tuple[str, str]:
    """The exact UTC window plus the Helsinki display time to put in a report header."""
    helsinki = timezone(timedelta(hours=2))
    return (
        f"{_aware(start).isoformat()} → {_aware(end).isoformat()} UTC",
        f"{_aware(start).astimezone(helsinki):%Y-%m-%d %H:%M} → {_aware(end).astimezone(helsinki):%Y-%m-%d %H:%M} EET",
    )
