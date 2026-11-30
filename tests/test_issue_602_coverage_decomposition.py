"""A change in discourse must not be a change in what was collected (#602).

The daily report may claim that a signifier rose. The claim is only about the political field if the mix of
sources did not move underneath it. These tests pin the arithmetic that separates the two, plus the two facts
that make a past report's numbers move without any record being wrong: sparse cells and late arrivals.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from laclaugpt_data_analysis.agent_coverage import (
    decompose_share,
    late_arrivals,
    stratum_table,
)

LABEL = "AI as class threat"


def record(platform: str, *, has_label: bool, day: int = 0, **source_extra) -> dict:
    analysis = {"signifiers": [{"label": LABEL}] if has_label else []}
    source = {
        "platform": platform,
        "created_at": datetime(2026, 11, 20, 12, tzinfo=UTC) + timedelta(days=day),
        **source_extra,
    }
    return {"source": source, "analysis": analysis}


def many(platform: str, n: int, *, has_label: bool, day: int = 0) -> list[dict]:
    return [record(platform, has_label=has_label, day=day) for _ in range(n)]


class TestStratumTable:
    def test_documents_and_hits_are_counted_per_stratum(self):
        table = stratum_table(
            many("rss", 3, has_label=True) + many("x", 2, has_label=False), label=LABEL
        )

        assert table["rss"] == {"documents": 3, "hits": 3}
        assert table["x"] == {"documents": 2, "hits": 0}

    def test_a_record_without_a_platform_is_named_unknown_not_dropped(self):
        table = stratum_table([{"source": {}, "analysis": {}}], label=LABEL)

        assert table == {"unknown": {"documents": 1, "hits": 0}}


class TestDecomposition:
    def test_the_three_terms_sum_to_the_observed_change(self):
        # Both strata change weight and rate, so interaction is non-zero and must still reconcile.
        current = many("rss", 10, has_label=True) + many("x", 30, has_label=False)
        baseline = many("rss", 30, has_label=False) + many("x", 10, has_label=False)

        result = decompose_share(current, baseline, label=LABEL)

        total = (
            result.composition_percentage_points
            + result.behaviour_percentage_points
            + result.interaction_percentage_points
        )
        assert total == pytest.approx(result.delta_percentage_points, abs=1e-6)

    def test_a_pure_mix_change_is_attributed_to_coverage(self):
        # Nothing new was said: the RSS stratum always discusses the label, the X stratum never does. Only the
        # number of documents from each changed.
        current = many("rss", 10, has_label=True) + many("x", 10, has_label=False)
        baseline = many("rss", 2, has_label=True) + many("x", 18, has_label=False)

        result = decompose_share(current, baseline, label=LABEL)

        assert result.delta_percentage_points > 0
        assert result.attributed_to_coverage is True
        assert abs(result.behaviour_percentage_points) < 1e-9

    def test_a_change_within_strata_is_not_attributed_to_coverage(self):
        # The mix is identical; both strata changed what they say.
        current = many("rss", 10, has_label=True) + many("x", 10, has_label=True)
        baseline = many("rss", 10, has_label=False) + many("x", 10, has_label=False)

        result = decompose_share(current, baseline, label=LABEL)

        assert result.attributed_to_coverage is False
        assert abs(result.composition_percentage_points) < 1e-9
        assert result.delta_percentage_points == pytest.approx(100.0)

    def test_an_empty_window_produces_no_share_and_no_trend(self):
        result = decompose_share([], many("rss", 5, has_label=True), label=LABEL)

        assert result.current_share is None
        assert result.delta_percentage_points is None
        assert result.attributed_to_coverage is None
        assert any("no documents" in note for note in result.notes)

    def test_a_thin_stratum_is_reported_as_sparse_rather_than_trusted(self):
        current = many("rss", 4, has_label=True) + many("x", 20, has_label=False)
        baseline = many("rss", 3, has_label=False) + many("x", 20, has_label=False)

        result = decompose_share(current, baseline, label=LABEL, min_cell=5)

        assert "rss" in result.sparse_cells
        assert any("sparse cells" in note for note in result.notes)

    def test_a_stratum_present_only_now_does_not_invent_a_zero_rate_before(self):
        current = many("rss", 5, has_label=True) + many("podcast", 5, has_label=False)
        baseline = many("rss", 5, has_label=True)

        result = decompose_share(current, baseline, label=LABEL)

        # podcast is new; its share dilutes the label. That is composition, not a claim that podcasts changed.
        assert result.delta_percentage_points < 0
        assert result.behaviour_percentage_points == pytest.approx(0.0, abs=1e-9)
        assert result.attributed_to_coverage is True


class TestLateArrivals:
    def test_a_record_stored_after_the_window_closed_is_counted_with_its_lag(self):
        end = datetime(2026, 11, 30, 0, tzinfo=UTC)
        rows = [
            {
                "source": {
                    "collected_at": "2026-11-29T23:00:00+00:00",
                    "inserted_at": "2026-11-30T02:00:00+00:00",
                }
            }
        ]

        report = late_arrivals(rows, window_start=end - timedelta(days=1), window_end=end)

        assert report["late_arrivals"] == 1
        assert report["worst_lag_seconds"] == 7200.0

    def test_a_record_stored_inside_the_window_is_not_late(self):
        end = datetime(2026, 11, 30, 0, tzinfo=UTC)
        rows = [
            {
                "source": {
                    "collected_at": "2026-11-29T23:00:00+00:00",
                    "inserted_at": "2026-11-29T23:05:00+00:00",
                }
            }
        ]

        assert (
            late_arrivals(rows, window_start=end - timedelta(days=1), window_end=end)[
                "late_arrivals"
            ]
            == 0
        )

    def test_a_record_from_outside_the_window_is_not_a_late_arrival(self):
        end = datetime(2026, 11, 30, 0, tzinfo=UTC)
        rows = [
            {
                "source": {
                    "collected_at": "2026-11-28T10:00:00+00:00",
                    "inserted_at": "2026-11-30T09:00:00+00:00",
                }
            }
        ]

        assert (
            late_arrivals(rows, window_start=end - timedelta(days=1), window_end=end)[
                "late_arrivals"
            ]
            == 0
        )


class TestTheReportExplainsItsOwnMovement:
    """The decomposition has to reach the report, not only exist as a function."""

    @staticmethod
    def _records(
        *, baseline_hits: int, current_hits: int, baseline_total: int = 20, current_total: int = 20
    ):
        from laclaugpt_data_analysis.canonical import CanonicalRecord, DiscourseObject

        start = datetime(2026, 11, 20, tzinfo=UTC)
        end = start + timedelta(days=8)
        rows = []
        for index in range(baseline_total):
            record = CanonicalRecord(source_url=f"https://example.invalid/b/{index}")
            record.source.created_at = start + timedelta(hours=index)
            record.source.platform = "x"
            record.analysis.status = "analyzed"
            record.analysis.signifiers = (
                [
                    DiscourseObject(
                        object_id="s", label="AI safety", kind="signifier", evidence_ids=["e"]
                    )
                ]
                if index < baseline_hits
                else []
            )
            rows.append(record)
        for index in range(current_total):
            record = CanonicalRecord(source_url=f"https://example.invalid/c/{index}")
            record.source.created_at = end - timedelta(hours=current_total - index)
            record.source.platform = "x"
            record.analysis.status = "analyzed"
            record.analysis.signifiers = (
                [
                    DiscourseObject(
                        object_id="s", label="AI safety", kind="signifier", evidence_ids=["e"]
                    )
                ]
                if index < current_hits
                else []
            )
            rows.append(record)
        return rows, end

    def test_a_change_inside_the_same_sources_is_not_blamed_on_coverage(self):
        from laclaugpt_data_analysis.agent_cartographer import build_daily_report

        records, end = self._records(baseline_hits=4, current_hits=8)

        report = build_daily_report(records, end=end, coverage_labels=("AI safety",))
        entry = report["coverage"]["labels"][0]

        assert entry["delta_percentage_points"] == pytest.approx(20.0)
        assert entry["composition_percentage_points"] == pytest.approx(0.0)
        assert entry["attributed_to_coverage"] is False

    def test_the_report_states_its_windows_and_the_late_arrival_count(self):
        from laclaugpt_data_analysis.agent_cartographer import build_daily_report

        records, end = self._records(baseline_hits=4, current_hits=8)

        report = build_daily_report(records, end=end, coverage_labels=("AI safety",))

        coverage = report["coverage"]
        assert coverage["current_window"] and coverage["baseline_window"]
        assert coverage["late_arrivals"]["late_arrivals"] == 0
        assert any("behaviour term" in note for note in coverage["limitations"])
