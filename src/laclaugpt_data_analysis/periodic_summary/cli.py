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



def _build_windows(
    args: argparse.Namespace,
    records: list[CanonicalRecord],
    interval: timedelta,
) -> list[tuple[datetime, datetime]]:
    """Compute time windows from CLI arguments.

    Returns a single explicit window (start/end), all corpus windows,
    or the latest completed window depending on which flag is set.
    """
    if args.start or args.end:
        if not (args.start and args.end):
            raise ValueError("--start/--end must be supplied together")
        return [
            (_ensure_aware(datetime.fromisoformat(args.start)),
             _ensure_aware(datetime.fromisoformat(args.end)))
        ]
    if args.all_windows:
        return corpus_windows(records, interval)
    # Default: latest completed window
    return [latest_completed_window(interval=interval)]


def _build_history_for_scope(
    existing: list[PeriodicDiscourseSummary],
    generated_all: list[PeriodicDiscourseSummary],
    requested_scope: SummaryScope,
    limit_before: datetime,
    history_depth: int,
) -> tuple[PeriodicDiscourseSummary | None, list[PeriodicDiscourseSummary]]:
    """Return (previous, history) for a single-scope window iteration."""
    history = sorted(
        [
            item
            for item in existing + generated_all
            if item.scope.key == requested_scope.key and item.window_end <= limit_before
        ],
        key=lambda item: item.window_end,
        reverse=True,
    )[:history_depth]
    previous = history[0] if history else None
    return previous, history[1:]


def _compute_previous_by_scope(
    existing: list[PeriodicDiscourseSummary],
    generated_all: list[PeriodicDiscourseSummary],
    limit_before: datetime,
) -> dict[str, PeriodicDiscourseSummary]:
    """Build a map of latest-per-scope summaries before *limit_before*."""
    previous_by_scope: dict[str, PeriodicDiscourseSummary] = {}
    for item in existing + generated_all:
        if item.window_end <= limit_before:
            current = previous_by_scope.get(item.scope.key)
            if current is None or item.window_end > current.window_end:
                previous_by_scope[item.scope.key] = item
    return previous_by_scope


def _generate_window_summaries(
    records: list[CanonicalRecord],
    project_id: str,
    start: datetime,
    end: datetime,
    existing: list[PeriodicDiscourseSummary],
    generated_all: list[PeriodicDiscourseSummary],
    requested_scope: SummaryScope | None,
    group_by: list[str],
    limits: PeriodicSummaryLimits,
) -> list[PeriodicDiscourseSummary]:
    """Generate summary records for a single (start, end) window."""
    if requested_scope:
        previous, history = _build_history_for_scope(
            existing, generated_all, requested_scope, start, limits.history_depth
        )
        return [
            build_periodic_summary(
                records,
                project_id=project_id,
                window_start=start,
                window_end=end,
                scope=requested_scope,
                previous=previous,
                history=history,
                limits=limits,
            )
        ]
    previous_by_scope = _compute_previous_by_scope(existing, generated_all, start)
    return grouped_summaries(
        records,
        project_id=project_id,
        window_start=start,
        window_end=end,
        group_by=group_by,
        previous=previous_by_scope,
        limits=limits,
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

    # Validate mutually-exclusive options early
    if args.scope and args.group_by:
        parser.error("--scope and --group-by are mutually exclusive")

    # Load input records
    records = _load_jsonl(args.input)
    interval = timedelta(hours=args.interval_hours)
    if interval.total_seconds() <= 0:
        parser.error("--interval-hours must be positive")

    # Configure limits
    limits = PeriodicSummaryLimits(
        history_depth=args.history_depth,
        max_labels_per_family=args.max_labels,
        max_evidence_refs_per_metric=args.max_evidence_refs,
    )

    # Parse scope (may raise; parser.error converts it cleanly)
    try:
        requested_scope = SummaryScope.parse(args.scope)
    except ValueError as exc:
        parser.error(str(exc))

    # Compute time windows
    windows = _build_windows(args, records, interval)

    # Load existing summaries filtered to this project
    existing = [item for item in _load_summaries(args.output) if item.project_id == args.project]

    # Generate summaries for each window
    generated_all: list[PeriodicDiscourseSummary] = []
    for start, end in windows:
        generated = _generate_window_summaries(
            records=records,
            project_id=args.project,
            start=start,
            end=end,
            existing=existing,
            generated_all=generated_all,
            requested_scope=requested_scope,
            group_by=args.group_by,
            limits=limits,
        )
        generated_all.extend(generated)

    _write_jsonl(args.output, generated_all)
    return 0
