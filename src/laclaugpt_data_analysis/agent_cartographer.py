"""Daily Discourse Cartographer report built from canonical AI26 records (#602).

The deterministic half of the role already exists in ``periodic_summary`` and
``agent_trends``; this module joins them into one on-demand daily report. It does
not call a model, does not write unless the caller saves the returned summary,
and does not invent a baseline when none exists.

The report is deliberately made of two layers:

* ``summary`` — the existing ``PeriodicDiscourseSummary`` contract, persisted
  through the existing repository;
* ``comparison`` — the deterministic verdict and label arithmetic that the
  narrative may cite.

A report can be generated twice for the same scope and window: both the summary
id and the report id are derived from the window, not from wall-clock time.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .agent_coverage import decompose_share, late_arrivals
from .agent_daily_summary import daily_comparison
from .agent_trends import compare_windows, stats_from_summary, utc_window
from .canonical import CanonicalRecord
from .interchange import read_jsonl
from .periodic_summary import (
    PeriodicDiscourseSummary,
    PeriodicSummaryRepository,
    SummaryScope,
    record_timestamp,
)

#: The two rolling baselines the daily comparison already materialises. Keeping
#: the map here refuses a silently unsupported "14-day" value.
BASELINE_KEYS = {7: "baseline_7d", 30: "baseline_30d"}


def build_daily_report(
    records: Iterable[CanonicalRecord],
    *,
    end: datetime,
    scope: SummaryScope | None = None,
    baseline_days: int = 7,
    label_field: str = "signifiers",
    revisions: Mapping[str, Any] | None = None,
    min_support: int = 5,
    coverage_labels: Sequence[str] = (),
    coverage_group: str = "platform",
    min_cell: int = 5,
) -> dict[str, Any]:
    """Build one daily report without a model call.

    ``end`` is the exclusive upper bound of the current window and must be
    timezone-aware. Records newer than ``end`` are excluded by the window
    arithmetic, so a late-arriving future row cannot leak into a historical
    report. The baseline is the contiguous period immediately before the
    current day; an absent baseline is a finding, not a zero.
    """
    if baseline_days not in BASELINE_KEYS:
        raise ValueError(f"baseline_days must be one of {sorted(BASELINE_KEYS)}")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must be timezone-aware")

    materialised = list(records)
    comparison = daily_comparison(
        materialised,
        end=end,
        scope=scope or SummaryScope(),
        revisions=dict(revisions or {}),
    )
    current = comparison["windows"]["current"]["summary"]
    baseline_key = BASELINE_KEYS[baseline_days]
    baseline = comparison["windows"][baseline_key]["summary"]

    current_stats = stats_from_summary(current, label_field=label_field)
    baseline_stats = stats_from_summary(baseline, label_field=label_field)
    trend = compare_windows(
        current=current_stats,
        baseline=baseline_stats,
        min_support=min_support,
    ).to_dict()

    summary = PeriodicDiscourseSummary.model_validate(current)
    baseline_summary = PeriodicDiscourseSummary.model_validate(baseline)
    baseline_start = baseline_summary.window_start
    window_utc, window_eest = utc_window(summary.window_start, summary.window_end)
    evidence_refs = list(summary.evidence_refs)
    report = {
        "operation": "analysis.summarize",
        "report_kind": "daily_discourse_cartographer",
        "schema_version": "1.0",
        "project_id": "ai26",
        "report_id": summary.id,
        "summary_id": summary.id,
        "scope": summary.scope.key,
        "window_utc": window_utc,
        "window_eest": window_eest,
        "window_start": summary.window_start.isoformat(),
        "window_end": summary.window_end.isoformat(),
        "data_as_of": summary.source_data_cutoff.isoformat()
        if summary.source_data_cutoff
        else None,
        "baseline_days": baseline_days,
        "baseline_key": baseline_key,
        "verdict": trend["verdict"],
        "comparison": trend,
        "analytical_denominator": comparison["windows"]["current"]["analyzed_denominator"],
        "failed_or_incomplete": comparison["windows"]["current"]["failed_or_incomplete"],
        "summary": current,
        "narrative": summary.narrative,
        "evidence_refs": evidence_refs,
        "limitations": [
            *comparison["limitations"],
            "The report compares source-time windows reconstructed from one authorized snapshot.",
            "The deterministic verdict constrains the narrative; it does not establish hegemony or articulation.",
        ],
        "counted_not_inferred": trend["counted_not_inferred"],
    }
    if coverage_labels:
        report["coverage"] = _coverage_section(
            materialised,
            current=(summary.window_start, summary.window_end),
            baseline=(baseline_start, summary.window_start),
            labels=tuple(coverage_labels),
            group_key=coverage_group,
            min_cell=min_cell,
            label_field=label_field,
        )
    return report


def _coverage_section(
    records: Sequence[CanonicalRecord],
    *,
    current: tuple[datetime, datetime],
    baseline: tuple[datetime, datetime],
    labels: tuple[str, ...],
    group_key: str,
    min_cell: int,
    label_field: str,
) -> dict[str, Any]:
    """Split each label's movement into what was collected and what was said (#602).

    The windows are the ones the summary already used, so the decomposition cannot drift from the report it
    explains. A label is reported even when it is absent from one side: absence is a finding, not a zero.
    """
    current_records = [
        r for r in records if (stamp := record_timestamp(r)) and current[0] <= stamp < current[1]
    ]
    baseline_records = [
        r for r in records if (stamp := record_timestamp(r)) and baseline[0] <= stamp < baseline[1]
    ]
    entries = [
        decompose_share(
            current_records,
            baseline_records,
            label=label,
            field=label_field,
            group_key=group_key,
            min_cell=min_cell,
        ).to_dict()
        for label in labels
    ]
    return {
        "group_key": group_key,
        "current_window": [current[0].isoformat(), current[1].isoformat()],
        "baseline_window": [baseline[0].isoformat(), baseline[1].isoformat()],
        "current_documents": len(current_records),
        "baseline_documents": len(baseline_records),
        "labels": entries,
        "late_arrivals": late_arrivals(
            current_records, window_start=current[0], window_end=current[1]
        ),
        "limitations": [
            "A share change is decomposed into composition, behaviour and interaction; only the behaviour term "
            "is a claim about discourse.",
            "A sparse stratum is reported with its rate and flagged; its rate is not evidence on its own.",
        ],
    }


def save_report(
    report: Mapping[str, Any],
    repository: PeriodicSummaryRepository,
) -> PeriodicDiscourseSummary:
    """Persist the report's summary through the existing repository.

    ``PeriodicSummaryRepository.save`` replaces by summary id, so retrying the
    same window is idempotent. The caller must not mutate the report's summary
    between generation and save.
    """
    summary = PeriodicDiscourseSummary.model_validate(report["summary"])
    repository.save(summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI: build a daily report from a canonical JSONL export."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="canonical JSONL records")
    parser.add_argument("--end", required=True, help="exclusive ISO-8601 end of the current window")
    parser.add_argument("--output", type=Path, help="write the report JSON here (default: stdout)")
    parser.add_argument("--scope", default="overall", help="overall or DIMENSION=VALUE")
    parser.add_argument("--baseline-days", type=int, default=7, choices=sorted(BASELINE_KEYS))
    parser.add_argument("--label-field", default="signifiers")
    parser.add_argument("--min-support", type=int, default=5)
    parser.add_argument("--save-summaries", type=Path, help="optional periodic-summary CSV store")
    args = parser.parse_args(argv)

    end = datetime.fromisoformat(args.end)
    records = read_jsonl(args.input)
    report = build_daily_report(
        records,
        end=end,
        scope=SummaryScope.parse(args.scope),
        baseline_days=args.baseline_days,
        label_field=args.label_field,
        min_support=args.min_support,
    )
    encoded = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(encoded, encoding="utf-8")
    else:
        print(encoded, end="")
    if args.save_summaries:
        from .storage import CsvStore

        save_report(report, PeriodicSummaryRepository(CsvStore(args.save_summaries)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
