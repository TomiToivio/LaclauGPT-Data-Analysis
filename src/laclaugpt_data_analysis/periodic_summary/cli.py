"""Command line entry point for building and writing periodic discourse summaries."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

from ..canonical import CanonicalRecord
from .aggregate import (
    _ensure_aware,
    build_periodic_summary,
    corpus_windows,
    grouped_summaries,
    latest_completed_window,
)
from .models import PeriodicDiscourseSummary, PeriodicSummaryLimits, SummaryScope


def _load_jsonl(path: Path) -> list[CanonicalRecord]:
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                records.append(CanonicalRecord.model_validate_json(line))
    return records


def _load_summaries(path: Path) -> list[PeriodicDiscourseSummary]:
    if not path.exists():
        return []
    items = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                items.append(PeriodicDiscourseSummary.model_validate_json(line))
    return items


def _write_jsonl(path: Path, summaries: Sequence[PeriodicDiscourseSummary]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    by_id = {item.id: item for item in _load_summaries(path)}
    by_id.update({item.id: item for item in summaries})
    ordered = sorted(
        by_id.values(),
        key=lambda item: (item.project_id, item.scope.key, item.window_start),
    )
    path.write_text(
        "".join(item.model_dump_json() + "\n" for item in ordered),
        encoding="utf-8",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate production periodic discourse summaries")
    parser.add_argument("--input", required=True, type=Path, help="Canonical-record JSONL")
    parser.add_argument("--output", required=True, type=Path, help="Summary JSONL")
    parser.add_argument("--project", required=True)
    parser.add_argument("--interval-hours", type=int, default=24)
    parser.add_argument("--start", "--from", dest="start")
    parser.add_argument("--end", "--to", dest="end")
    parser.add_argument("--all-windows", action="store_true")
    parser.add_argument("--group-by", action="append", default=[])
    parser.add_argument("--scope", help="overall or DIMENSION=VALUE")
    parser.add_argument("--history-depth", type=int, default=7)
    parser.add_argument("--max-labels", type=int, default=100)
    parser.add_argument("--max-evidence-refs", type=int, default=50)
    args = parser.parse_args(argv)

    records = _load_jsonl(args.input)
    interval = timedelta(hours=args.interval_hours)
    if interval.total_seconds() <= 0:
        parser.error("--interval-hours must be positive")
    limits = PeriodicSummaryLimits(
        history_depth=args.history_depth,
        max_labels_per_family=args.max_labels,
        max_evidence_refs_per_metric=args.max_evidence_refs,
    )
    try:
        requested_scope = SummaryScope.parse(args.scope)
    except ValueError as exc:
        parser.error(str(exc))
    if args.scope and args.group_by:
        parser.error("--scope and --group-by are mutually exclusive")
    if args.start or args.end:
        if not (args.start and args.end):
            parser.error("--start/--end must be supplied together")
        windows = [
            (
                _ensure_aware(datetime.fromisoformat(args.start)),
                _ensure_aware(datetime.fromisoformat(args.end)),
            )
        ]
    elif args.all_windows:
        windows = corpus_windows(records, interval)
    else:
        windows = [latest_completed_window(interval=interval)]

    existing = [item for item in _load_summaries(args.output) if item.project_id == args.project]
    generated_all: list[PeriodicDiscourseSummary] = []
    for start, end in windows:
        if args.scope:
            history = sorted(
                [
                    item
                    for item in existing + generated_all
                    if item.scope.key == requested_scope.key and item.window_end <= start
                ],
                key=lambda item: item.window_end,
                reverse=True,
            )[: limits.history_depth]
            previous = history[0] if history else None
            generated = [
                build_periodic_summary(
                    records,
                    project_id=args.project,
                    window_start=start,
                    window_end=end,
                    scope=requested_scope,
                    previous=previous,
                    history=history[1:],
                    limits=limits,
                )
            ]
        else:
            previous_by_scope: dict[str, PeriodicDiscourseSummary] = {}
            for item in existing + generated_all:
                if item.window_end <= start:
                    current = previous_by_scope.get(item.scope.key)
                    if current is None or item.window_end > current.window_end:
                        previous_by_scope[item.scope.key] = item
            generated = grouped_summaries(
                records,
                project_id=args.project,
                window_start=start,
                window_end=end,
                group_by=args.group_by,
                previous=previous_by_scope,
                limits=limits,
            )
        generated_all.extend(generated)
    _write_jsonl(args.output, generated_all)
    return 0
