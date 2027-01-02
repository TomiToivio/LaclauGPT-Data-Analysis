"""Deterministic trend CLI for the AI26 Discourse Analyst (issue #602).

Reads the stored periodic summaries and prints the arithmetic a report may cite. No model call, no
writes, no network beyond MongoDB.

    python -m laclaugpt_data_analysis.agent_trends_cli trends --window-days 1 --baseline-days 7
    python -m laclaugpt_data_analysis.agent_trends_cli trends --label-field formations --json
    python -m laclaugpt_data_analysis.agent_trends_cli report-status
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any

from .agent_trends import (
    compare_windows,
    merge_baseline,
    rolling_windows,
    stats_from_summary,
    utc_window,
)

DEFAULT_COLLECTION = "ai26__periodic_summaries"


def _collection(name: str | None = None) -> Any:
    from pymongo import MongoClient

    uri = os.environ.get("LACLAUGPT_MONGODB_URI")
    database = os.environ.get("LACLAUGPT_MONGODB_DATABASE")
    if not uri or not database:
        raise SystemExit("LACLAUGPT_MONGODB_URI and LACLAUGPT_MONGODB_DATABASE must be set")
    return MongoClient(uri)[database][name or DEFAULT_COLLECTION]


def _summaries(
    collection: Any, *, project_id: str, limit: int, scope_key: str = "overall"
) -> list[dict[str, Any]]:
    """Read `PeriodicSummaryRepository` rows and return the decoded summary payloads.

    The repository stores each summary as a row with a `payload_json` field (see
    `periodic_summary.PeriodicSummaryRepository._encode`). Reading the encoded row's own top-level
    fields instead would silently produce empty windows, so the decode happens here, once, and every
    consumer above works on the same summary shape the pipeline produced.
    """
    rows = (
        collection.find(
            {
                "scope_key": scope_key,
                "$or": [{"payload": {"$exists": True}}, {"payload_json": {"$exists": True}}],
            },
            {"_id": 0, "payload": 1, "payload_json": 1, "window_start": 1, "window_end": 1},
        )
        .sort("window_end", -1)
        .limit(limit)
    )
    decoded: list[dict[str, Any]] = []
    for row in rows:
        raw = row.get("payload")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except ValueError:
                raw = None
        if raw is None:
            raw = row.get("payload_json")
        try:
            payload = json.loads(str(raw)) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            continue
        if not isinstance(payload, dict) or "statistics" not in payload:
            continue
        payload.setdefault("window_start", row.get("window_start"))
        payload.setdefault("window_end", row.get("window_end"))
        if str(payload.get("project_id") or "") != project_id:
            continue
        decoded.append(payload)
    decoded.sort(key=lambda item: str(item.get("window_end") or ""), reverse=True)
    return decoded[:limit]


def _cmd_trends(args: argparse.Namespace) -> int:
    collection = _collection(args.collection)
    summaries = _summaries(
        collection, project_id=args.project_id, limit=args.lookback, scope_key=args.scope_key
    )
    if not summaries:
        print(json.dumps({"error": "no periodic summaries stored for this project"}))
        return 2

    current_doc, baseline_docs = rolling_windows(
        summaries, window_days=args.window_days, baseline_days=args.baseline_days
    )
    current = stats_from_summary(current_doc, label_field=args.label_field)
    if not baseline_docs:
        # No history is a finding, not a crash: the analyst writes "insufficient history" rather than
        # inventing a baseline by comparing the window with itself.
        print(
            json.dumps(
                {
                    "operation": "analysis.trends",
                    "project_id": args.project_id,
                    "verdict": "insufficient_history",
                    "warnings": [
                        "no baseline summaries precede the current window; nothing can be compared yet"
                    ],
                    "current": {
                        "records": current.record_count,
                        "window_end": current.window_end.isoformat(),
                    },
                },
                indent=2,
            )
        )
        return 0
    baseline = stats_from_summary(
        merge_baseline(baseline_docs) if len(baseline_docs) > 1 else baseline_docs[0],
        label_field=args.label_field,
    )
    comparison = compare_windows(
        current=current,
        baseline=baseline,
        labels=args.label or None,
        min_support=args.min_support,
        min_window_records=args.min_window_records,
    ).to_dict()

    utc, display = utc_window(current.window_start, current.window_end)
    payload = {
        "operation": "analysis.trends",
        "project_id": args.project_id,
        "label_field": args.label_field,
        "window_utc": utc,
        "window_eest": display,
        "summaries_used": {
            "current": 1,
            "baseline": len(baseline_docs),
            "ids": [baseline_docs[0].get("id") if baseline_docs else None],
        },
        **comparison,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"window   {utc}   ({display})")
        print(f"verdict  {payload['verdict']}")
        print(f"current  {current.record_count} records ({current.per_day:.1f}/day)")
        print(f"baseline {baseline.record_count} records ({baseline.per_day:.1f}/day)")
        print(f"coverage change {payload['coverage']['record_change']:+.1%}")
        for trend in payload["labels"][: args.top]:
            print(
                f"  {trend['status']:20} {trend['label'][:40]:40} "
                f"{trend['baseline_share']:.1%} → {trend['current_share']:.1%} "
                f"({trend['share_change']:+.1%})"
            )
        for warning in payload["warnings"]:
            print(f"  ! {warning}")
    return 0


def _cmd_report_status(args: argparse.Namespace) -> int:
    collection = _collection(args.collection)
    summaries = _summaries(
        collection, project_id=args.project_id, limit=args.lookback, scope_key=args.scope_key
    )
    if not summaries:
        print(json.dumps({"operation": "analysis.report_status", "reports": []}))
        return 0
    latest = summaries[0]
    superseded = [
        {"id": item.get("id"), "window_end": item.get("window_end")}
        for item in summaries[1:]
        if item.get("window_end") == latest.get("window_end")
    ]
    status = {
        "operation": "analysis.report_status",
        "project_id": args.project_id,
        "current": {
            "id": latest.get("id"),
            "window_start": latest.get("window_start"),
            "window_end": latest.get("window_end"),
            "generated_at": latest.get("generated_at"),
            "schema_version": latest.get("schema_version"),
        },
        "superseded_same_window": superseded,
        "history": [
            {"id": item.get("id"), "window_end": item.get("window_end")}
            for item in summaries[: args.top]
        ],
    }
    print(json.dumps(status, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser with trends and report-status subcommands."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project-id", default="ai26")
    parser.add_argument("--collection", default=None)
    parser.add_argument(
        "--scope-key", default="overall", help="summary scope to trend (default overall)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    trends = sub.add_parser("trends", help="compare the current window against a rolling baseline")
    trends.add_argument("--window-days", type=int, default=1)
    trends.add_argument("--baseline-days", type=int, default=7)
    trends.add_argument(
        "--label-field",
        default="signifiers",
        choices=["signifiers", "formations", "topics", "frontiers", "affects", "us", "them"],
    )
    trends.add_argument("--label", action="append", help="restrict to these labels (repeatable)")
    trends.add_argument("--min-support", type=int, default=5)
    trends.add_argument("--min-window-records", type=int, default=20)
    trends.add_argument("--lookback", type=int, default=60, help="summaries to read at most")
    trends.add_argument("--top", type=int, default=15)
    trends.add_argument("--json", action="store_true")
    trends.set_defaults(func=_cmd_trends)

    status = sub.add_parser("report-status", help="which report is current, and what superseded it")
    status.add_argument("--lookback", type=int, default=20)
    status.add_argument("--top", type=int, default=10)
    status.add_argument("--json", action="store_true", help="accepted for a uniform interface")
    status.set_defaults(func=_cmd_report_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry-point for deterministic trend analysis of periodic summaries."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
