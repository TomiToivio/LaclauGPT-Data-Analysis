"""Daily Cartographer report: deterministic arithmetic, no future leakage, idempotent save."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from laclaugpt_data_analysis.agent_cartographer import build_daily_report, main, save_report
from laclaugpt_data_analysis.canonical import CanonicalRecord, DiscourseObject
from laclaugpt_data_analysis.periodic_summary import PeriodicSummaryRepository
from laclaugpt_data_analysis.storage import CsvStore

T0 = datetime(2026, 11, 20, tzinfo=UTC)
END = T0 + timedelta(days=8)


def _record(url: str, when: datetime, label: str, *, status: str = "analyzed") -> CanonicalRecord:
    record = CanonicalRecord(source_url=url)
    record.source.created_at = when
    record.source.author = "author-a"
    record.source.platform = "x"
    record.source.language = "en"
    record.analysis.status = status
    record.analysis.signifiers = [
        DiscourseObject(
            object_id=f"signifier:{url}",
            label=label,
            kind="signifier",
            evidence_ids=[f"evidence:{url}"],
        )
    ]
    return record


def _window_records(
    *, start: datetime, days: int, total: int, label: str, label_count: int
) -> list[CanonicalRecord]:
    records: list[CanonicalRecord] = []
    for index in range(total):
        # Spread records through the window; the exact distribution inside the day is irrelevant.
        when = start + timedelta(days=index % days, seconds=index)
        records.append(
            _record(
                f"https://example.invalid/{start.date()}/{index}",
                when,
                label if index < label_count else "other",
            )
        )
    return records


def _baseline_and_current(
    *, baseline_total: int = 100, current_total: int = 100
) -> list[CanonicalRecord]:
    return [
        *_window_records(
            start=T0,
            days=7,
            total=baseline_total,
            label="AI safety",
            label_count=max(1, baseline_total // 5),
        ),
        *_window_records(
            start=END - timedelta(days=1),
            days=1,
            total=current_total,
            label="AI safety",
            label_count=max(1, current_total * 2 // 5),
        ),
    ]


def test_a_rising_share_is_reported_with_resolvable_evidence() -> None:
    report = build_daily_report(
        _baseline_and_current(baseline_total=700, current_total=100), end=END
    )

    assert report["verdict"] == "comparable"
    trends = {item["label"]: item for item in report["comparison"]["labels"]}
    assert trends["AI safety"]["status"] == "rising"
    assert report["report_id"].startswith("periodic:")
    assert report["evidence_refs"]
    urls = {item.source_url for item in _baseline_and_current()}
    assert set(report["evidence_refs"]) <= urls
    assert "counted_not_inferred" in report


def test_a_shrinking_corpus_confounds_the_same_rising_share() -> None:
    # 700 baseline records over seven days = 100/day; 40 current records = 40/day.
    report = build_daily_report(
        _baseline_and_current(baseline_total=700, current_total=40), end=END
    )

    assert report["verdict"] == "coverage_confounded"
    assert any("denominator" in warning for warning in report["comparison"]["warnings"])


def test_records_after_the_window_never_leak_into_the_report() -> None:
    records = _baseline_and_current()
    future_url = "https://example.invalid/future/not-in-window"
    records.append(_record(future_url, END + timedelta(hours=1), "future"))

    report = build_daily_report(records, end=END)

    assert future_url not in report["evidence_refs"]
    assert report["summary"]["statistics"]["coverage"]["record_count"] == 100
    assert all(item["label"] != "future" for item in report["comparison"]["labels"])


def test_retrying_the_same_window_is_idempotent_in_the_repository(tmp_path) -> None:
    report = build_daily_report(_baseline_and_current(), end=END)
    repository = PeriodicSummaryRepository(CsvStore(tmp_path / "summaries.csv"))

    first = save_report(report, repository)
    second = save_report(report, repository)

    assert first.id == second.id == report["summary_id"]
    assert len(repository.read()) == 1


def test_conflicting_duplicate_source_versions_are_refused() -> None:
    records = _baseline_and_current()
    duplicate = _record(records[0].source_url, T0 + timedelta(days=1), "AI safety")
    with pytest.raises(ValueError, match="conflicting"):
        build_daily_report([*records, duplicate], end=END)


def test_unanalysed_records_do_not_enter_the_analytical_denominator() -> None:
    records = _baseline_and_current()
    records.append(
        _record(
            "https://example.invalid/failed/row",
            END - timedelta(hours=2),
            "AI safety",
            status="failed",
        )
    )

    report = build_daily_report(records, end=END)

    assert report["failed_or_incomplete"] == 1
    assert report["analytical_denominator"] == 100


def test_the_cli_writes_the_same_report_from_jsonl(tmp_path) -> None:
    records = _baseline_and_current(baseline_total=700, current_total=100)
    source = tmp_path / "canonical.jsonl"
    source.write_text(
        "".join(record.model_dump_json() + "\n" for record in records), encoding="utf-8"
    )
    output = tmp_path / "report.json"

    rc = main(
        [
            "--input",
            str(source),
            "--end",
            END.isoformat(),
            "--baseline-days",
            "7",
            "--output",
            str(output),
        ]
    )

    assert rc == 0
    report = __import__("json").loads(output.read_text(encoding="utf-8"))
    assert report["verdict"] == "comparable"
    assert report["summary_id"] == report["report_id"]
    assert report["summary"]["project_id"] == "ai26"

