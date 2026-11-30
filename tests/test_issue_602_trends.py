"""Deterministic trend comparison for the Discourse Analyst (issue #602).

Synthetic fixtures only. These tests are about arithmetic and about refusing to over-read it: a share
that rises because the corpus shrank is not a shift in the discourse, and the tool has to say so.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from laclaugpt_data_analysis.agent_trends import (
    COVERAGE_SHIFT_LIMIT,
    WindowStats,
    compare_windows,
    merge_baseline,
    rolling_windows,
    stats_from_summary,
    utc_window,
)

DAY = timedelta(days=1)
T0 = datetime(2026, 11, 20, tzinfo=timezone.utc)


def window(
    *,
    start_day: int,
    days: int = 1,
    records: int,
    labels: dict[str, int],
    sources: dict[str, int] | None = None,
    late: int = 0,
) -> WindowStats:
    return WindowStats(
        window_start=T0 + start_day * DAY,
        window_end=T0 + (start_day + days) * DAY,
        record_count=records,
        label_counts=labels,
        source_counts=sources or {"x": records},
        late_arrivals=late,
    )


def summary(
    *,
    start_day: int,
    records: int,
    labels: dict[str, int],
    sources: dict[str, int] | None = None,
    field: str = "signifiers",
) -> dict:
    return {
        "project_id": "ai26",
        "window_start": (T0 + start_day * DAY).isoformat(),
        "window_end": (T0 + (start_day + 1) * DAY).isoformat(),
        "statistics": {
            "coverage": {
                "record_count": records,
                "source_distribution": sources or {"x": records},
                "language_distribution": {"en": records},
            },
            field: [{"label": label, "count": count} for label, count in labels.items()],
        },
    }


def test_a_rising_share_is_reported_as_rising() -> None:
    current = window(start_day=7, records=100, labels={"AI safety": 40, "AI boom": 20})
    baseline = window(start_day=0, records=100, labels={"AI safety": 20, "AI boom": 20})

    result = compare_windows(current=current, baseline=baseline)
    trends = {trend.label: trend for trend in result.labels}

    assert result.verdict == "comparable"
    assert trends["AI safety"].status == "rising"
    assert trends["AI safety"].share_change == pytest.approx(0.2, abs=1e-9)
    assert trends["AI boom"].status == "stable"


def test_a_declining_share_is_reported_as_declining() -> None:
    current = window(start_day=7, records=100, labels={"AI doomerism": 5})
    baseline = window(start_day=0, records=100, labels={"AI doomerism": 30})

    trend = {t.label: t for t in compare_windows(current=current, baseline=baseline).labels}[
        "AI doomerism"
    ]

    assert trend.status == "declining"
    assert trend.share_change == pytest.approx(-0.25, abs=1e-9)


def test_a_shrinking_corpus_confounds_a_rising_share() -> None:
    # The label looks like it doubled in share, but the corpus fell by more than the threshold, so the
    # honest verdict is "this may be a denominator artefact".
    current = window(start_day=7, records=40, labels={"AI safety": 20})
    baseline = window(start_day=0, records=100, labels={"AI safety": 25})

    result = compare_windows(current=current, baseline=baseline)

    assert result.coverage_change < -COVERAGE_SHIFT_LIMIT
    assert result.verdict == "coverage_confounded"
    assert any("denominator" in warning for warning in result.warnings)


def test_a_changed_source_mix_confounds_a_comparison() -> None:
    current = window(
        start_day=7, records=100, labels={"AI safety": 50}, sources={"x": 95, "rss": 5}
    )
    baseline = window(
        start_day=0, records=100, labels={"AI safety": 45}, sources={"x": 50, "rss": 50}
    )

    result = compare_windows(current=current, baseline=baseline)

    assert result.verdict == "coverage_confounded"
    assert any("largest source" in warning for warning in result.warnings)


def test_sparse_windows_are_named_rather_than_interpreted() -> None:
    current = window(start_day=7, records=3, labels={"AI safety": 2})
    baseline = window(start_day=0, records=4, labels={"AI safety": 2})

    result = compare_windows(current=current, baseline=baseline)

    assert result.verdict == "sparse"
    assert any("sparse window" in warning for warning in result.warnings)


def test_a_label_with_too_few_observations_gets_no_verdict() -> None:
    current = window(start_day=7, records=100, labels={"tiny": 2})
    baseline = window(start_day=0, records=100, labels={"tiny": 1})

    trend = compare_windows(current=current, baseline=baseline).labels[0]

    assert trend.status == "insufficient_support"
    assert "fewer than" in trend.note


def test_windows_of_different_length_are_flagged_and_rates_are_used() -> None:
    current = window(start_day=7, days=2, records=100, labels={"AI safety": 30})
    baseline = window(start_day=0, days=1, records=50, labels={"AI safety": 15})

    result = compare_windows(current=current, baseline=baseline)

    # A 1-day baseline cannot represent a 2-day window: that is the defect the warning names.
    assert any("shorter than the current window" in warning for warning in result.warnings)
    # 100 records over 2 days equals 50 over 1 day: no coverage change, despite the raw counts.
    assert result.coverage_change == pytest.approx(0.0, abs=1e-9)


def test_late_arrivals_are_reported_as_a_revision() -> None:
    current = window(start_day=7, records=100, labels={"AI safety": 40}, late=7)

    result = compare_windows(
        current=current, baseline=window(start_day=0, records=100, labels={"AI safety": 40})
    )

    assert any("watermark" in warning for warning in result.warnings)


def test_the_output_never_claims_hegemony_or_articulation() -> None:
    result = compare_windows(
        current=window(start_day=7, records=100, labels={"AI safety": 40}),
        baseline=window(start_day=0, records=100, labels={"AI safety": 20}),
    ).to_dict()

    assert "counted_not_inferred" in result
    assert "establishes hegemony" in result["counted_not_inferred"]
    assert "articulation" in result["counted_not_inferred"]


def test_stats_are_read_from_a_stored_summary() -> None:
    stats = stats_from_summary(summary(start_day=3, records=12, labels={"AI safety": 4}))

    assert stats.record_count == 12
    assert stats.label_counts == {"AI safety": 4}
    assert stats.source_counts == {"x": 12}


def test_summaries_roll_into_a_current_window_and_a_baseline() -> None:
    summaries = [summary(start_day=day, records=10, labels={"AI safety": day}) for day in range(10)]

    current, baseline = rolling_windows(summaries, window_days=1, baseline_days=7)

    # The current window is the most recent day, the baseline the seven before it.
    assert stats_from_summary(current).record_count == 10
    assert len(baseline) == 7
    # The baseline is contiguous and immediately precedes the current window.
    assert datetime.fromisoformat(baseline[-1]["window_end"]) == datetime.fromisoformat(
        current["window_start"]
    )


def test_no_future_data_leaks_into_a_comparison() -> None:
    summaries = [summary(start_day=day, records=10, labels={"AI safety": day}) for day in range(6)]

    current, baseline = rolling_windows(summaries, window_days=1, baseline_days=3)

    current_start = datetime.fromisoformat(current["window_start"])
    # Every baseline window ends at or before the current window starts.
    for item in baseline:
        assert datetime.fromisoformat(item["window_end"]) <= current_start


def test_merging_a_baseline_sums_disjoint_counts_without_recounting() -> None:
    merged = merge_baseline(
        [
            summary(start_day=0, records=10, labels={"AI safety": 3}, sources={"x": 10}),
            summary(start_day=1, records=20, labels={"AI safety": 5}, sources={"x": 15, "rss": 5}),
        ]
    )

    stats = stats_from_summary(merged)
    assert stats.record_count == 30
    assert stats.label_counts == {"AI safety": 8}
    assert stats.source_counts == {"x": 25, "rss": 5}


def test_the_header_carries_utc_and_helsinki_display_time() -> None:
    utc, display = utc_window(T0, T0 + DAY)

    assert "UTC" in utc
    assert "EET" in display
    assert display.startswith("2026-11-20 02:00")


def test_no_baseline_is_a_finding_not_a_crash() -> None:
    import contextlib
    import io

    from laclaugpt_data_analysis.agent_trends_cli import main as cli_main

    class FakeCursor:
        def __init__(self, docs):
            self.docs = docs

        def sort(self, *a, **k):
            return self

        def limit(self, *a, **k):
            return self

        def __iter__(self):
            return iter(self.docs)

    stored = summary(start_day=0, records=10, labels={"AI safety": 1})
    row = {
        "payload": stored,
        "window_start": stored["window_start"],
        "window_end": stored["window_end"],
    }

    class FakeCollection:
        def find(self, *a, **k):
            return FakeCursor([row])

    import laclaugpt_data_analysis.agent_trends_cli as cli

    cli._collection = lambda name=None: FakeCollection()
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli_main(["trends"])
    payload = __import__("json").loads(buffer.getvalue())
    assert code == 0
    assert payload["verdict"] == "insufficient_history"
