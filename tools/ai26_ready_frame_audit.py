"""Measure the AI26 ready frame against what has actually been analysed (#429).

The seeding order is ``(source_priority, published_at DESC, source_url)`` and a cycle stops after
``LACLAUGPT_MAX_TASKS`` publications. When one priority tier is larger than a cycle's capacity, the
tiers behind it are never reached — the ready frame keeps growing while a fixed pool of documents
is never analysed at all. Nothing in the pipeline reports that, because every individual cycle
looks healthy: it examined a few thousand records and published its ten.

This tool makes the property visible and checkable:

* the ready frame in the seeding order, with the position where each platform's first
  never-analysed document sits — the number that explains why it is never reached;
* per-platform analysed share, so a platform that is falling behind is visible as a trend
  rather than as an anecdote;
* the never-analysed pool by platform and publication month, which is the backlog the
  priority order is starving.

**Generation coverage (#767).** "Analysed" above means *any* stored result for the source, from any
generation of the code, prompt or generation settings. A result written under older settings is not a
wrong answer to the old question; it is not an answer to the current one. So the audit also reports, per
platform, how many documents carry a result from the **current** ``generation_fingerprint`` and how many
are stale-only. Without that number a corpus-wide share silently mixes several generations of method in
unknown proportion, while every cycle still looks healthy.

It is read-only: it never writes to the store, and it never publishes a task.

Usage::

    set -a; . ./.env; set +a
    .venv/bin/python tools/ai26_ready_frame_audit.py --json
    .venv/bin/python tools/ai26_ready_frame_audit.py --project-id ai26 --fail-under 0.80
    .venv/bin/python tools/ai26_ready_frame_audit.py --current-fingerprint 3d245db9... \
        --fail-under-current 0.50

Exit codes: 0 measured and within the given bounds, 1 a platform is below ``--fail-under`` (or below
``--fail-under-current`` when that gate is given), 2 the store could not be read.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from laclaugpt_data_analysis.result_selection import normalize_timestamp

#: The platform whose documents were deliberately closed (#401) and are therefore excluded from
#: the starvation verdict. It is still reported, because a closed stratum that is visible is
#: different from one that has quietly gone missing.
CLOSED_PLATFORMS = frozenset({"x"})

#: A platform whose analysed share falls below this is behind, not merely uneven. The issue states
#: the paper's evaluation sample is drawn from analysed documents, so an under-represented platform
#: is a coverage property of Phase 1 rather than an operational detail.
DEFAULT_FAIL_UNDER = 0.80


def platform_of(record: Mapping[str, Any]) -> str:
    source = record.get("source") or {}
    platform = source.get("platform") if isinstance(source, Mapping) else None
    return str(platform or "unknown")


def month_of(record: Mapping[str, Any]) -> str:
    handoff = record.get("handoff") or {}
    value = handoff.get("published_at") if isinstance(handoff, Mapping) else None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m")
    text = str(value or "")
    return text[:7] if len(text) >= 7 else "unknown"


def seeding_order(records: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Sort the ready frame exactly as ``MongoCollectionHandoff.ready_handoffs`` sorts it.

    Reproducing the order here rather than trusting a caller's query is the point: the audit must
    measure the frame the worker will actually walk, including the ``published_at DESC`` tiebreak
    that pushes October to the back.
    """
    return sorted(
        records,
        key=lambda record: (
            int((record.get("handoff") or {}).get("source_priority") or 0),
            _descending_timestamp((record.get("handoff") or {}).get("published_at")),
            str(record.get("source_url") or ""),
        ),
    )


def _descending_timestamp(value: Any) -> float:
    """A key that sorts newest-first inside an ascending sort."""
    if isinstance(value, datetime):
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return -moment.timestamp()
    text = str(value or "")
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            return -datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
    return 0.0


def newest_fingerprint(rows: Iterable[Mapping[str, Any]]) -> str:
    """The ``generation_fingerprint`` on the most recently created result row (#767).

    Used only when the operator does not name the current fingerprint: the newest row is the one the
    running code last wrote, so its generation is the best available stand-in. Ties and unreadable
    timestamps resolve to the first row seen, which makes the answer deterministic rather than
    dependent on Mongo's return order.
    """
    newest: tuple[datetime, str] = (datetime.min.replace(tzinfo=timezone.utc), "")
    for row in rows:
        moment = normalize_timestamp(row.get("created_at"))
        if moment is None:
            continue
        candidate = str(row.get("generation_fingerprint") or "")
        if moment >= newest[0]:
            newest = (moment, candidate)
    return newest[1]


def audit(
    records: Sequence[Mapping[str, Any]],
    analysed_urls: Iterable[str],
    current_urls: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Summarise the frame: per-platform shares, first unreached position, backlog by month.

    ``current_urls`` is the subset of analysed sources whose stored result was produced by the current
    generation settings (#767). Omitting it keeps the #429 report exactly as it was.
    """
    done = set(analysed_urls)
    current = None if current_urls is None else set(current_urls)
    ordered = seeding_order(records)

    ready: dict[str, int] = defaultdict(int)
    analysed: dict[str, int] = defaultdict(int)
    current_only: dict[str, int] = defaultdict(int)
    first_unanalysed: dict[str, int] = {}
    backlog_months: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for position, record in enumerate(ordered, start=1):
        platform = platform_of(record)
        ready[platform] += 1
        url = str(record.get("source_url") or "")
        if url in done:
            analysed[platform] += 1
            if current is not None and url in current:
                current_only[platform] += 1
            continue
        first_unanalysed.setdefault(platform, position)
        backlog_months[platform][month_of(record)] += 1

    platforms = {}
    for platform in sorted(ready):
        share = analysed[platform] / ready[platform] if ready[platform] else 0.0
        row: dict[str, Any] = {
            "ready": ready[platform],
            "analysed": analysed[platform],
            "share": round(share, 4),
            "first_never_analysed_position": first_unanalysed.get(platform),
            "closed_stratum": platform in CLOSED_PLATFORMS,
            "never_analysed": sum(backlog_months[platform].values()),
            "never_analysed_by_month": dict(sorted(backlog_months[platform].items())),
        }
        if current is not None:
            # Stale-only is the population that looks analysed to every #429 measure and still has no
            # answer to the question the running code asks. Naming it separately is the whole point.
            row["current"] = current_only[platform]
            row["current_share"] = (
                round(current_only[platform] / ready[platform], 4) if ready[platform] else 0.0
            )
            row["stale_only"] = analysed[platform] - current_only[platform]
        platforms[platform] = row

    reachable = {
        name: row["first_never_analysed_position"]
        for name, row in platforms.items()
        if not row["closed_stratum"] and row["first_never_analysed_position"]
    }
    report: dict[str, Any] = {
        "ready": len(ordered),
        "analysed": sum(1 for record in ordered if str(record.get("source_url") or "") in done),
        "never_analysed": sum(row["never_analysed"] for row in platforms.values()),
        "platforms": platforms,
        "first_never_analysed": reachable,
        # The reachable tail starts where the cheapest tier ends: a cycle of N publications cannot
        # pass a tier that is larger than the walk it can afford (#429).
        "deepest_tier_boundary": max(
            (row["first_never_analysed_position"] or 0 for row in platforms.values()),
            default=0,
        ),
    }
    if current is not None:
        report["current"] = sum(row["current"] for row in platforms.values())
        report["current_share"] = round(report["current"] / len(ordered), 4) if ordered else 0.0
        # Everything counted as analysed by #429 that still has no result from the current generation.
        report["stale_only"] = report["analysed"] - report["current"]
    return report


def verdict(
    report: Mapping[str, Any],
    *,
    fail_under: float = DEFAULT_FAIL_UNDER,
    fail_under_current: float | None = None,
) -> list[str]:
    """Name the platforms that are behind, ignoring closed strata.

    ``fail_under`` is the #429 gate on "analysed at all". ``fail_under_current`` is the #767 gate on
    "analysed by the current generation"; it is opt-in because a fingerprint change legitimately drops
    every platform to zero coverage for a while, and a gate that fires on every prompt revision trains
    its reader to ignore it.
    """
    problems = []
    for platform, row in report["platforms"].items():
        if row["closed_stratum"] or not row["ready"]:
            continue
        if row["share"] < fail_under:
            problems.append(
                f"{platform}: {row['analysed']}/{row['ready']} analysed "
                f"({row['share']:.1%}), first unanalysed at position "
                f"{row['first_never_analysed_position']}"
            )
        if fail_under_current is not None and "current_share" in row:
            if row["current_share"] < fail_under_current:
                problems.append(
                    f"{platform}: {row['current']}/{row['ready']} analysed by the current generation "
                    f"({row['current_share']:.1%}), {row['stale_only']} stale-only"
                )
    return problems


def render(report: Mapping[str, Any]) -> str:
    """Render the table; the generation columns appear only when coverage was measured."""
    generation = "current" in report
    lines = [
        f"ready {report['ready']}  analysed {report['analysed']}  "
        f"never analysed {report['never_analysed']}",
    ]
    if generation:
        lines.append(
            f"current generation {report['current']} ({report['current_share']:.1%})  "
            f"stale-only {report['stale_only']}"
        )
    lines.append("")
    if generation:
        lines.append(
            "| platform | ready | analysed | share | current | current share | stale-only "
            "| first never-analysed |"
        )
        lines.append("|---|---|---|---|---|---|---|---|")
    else:
        lines.append("| platform | ready | analysed | share | first never-analysed |")
        lines.append("|---|---|---|---|---|")

    for platform, row in report["platforms"].items():
        flag = " (closed stratum)" if row["closed_stratum"] else ""
        position = row["first_never_analysed_position"] or "-"
        cells = [
            f"{platform}{flag}",
            str(row["ready"]),
            str(row["analysed"]),
            f"{row['share']:.1%}",
        ]
        if generation:
            cells += [str(row["current"]), f"{row['current_share']:.1%}", str(row["stale_only"])]
        cells.append(str(position))
        lines.append("| " + " | ".join(cells) + " |")
    months = {
        (platform, month): count
        for platform, row in report["platforms"].items()
        for month, count in row["never_analysed_by_month"].items()
    }
    if months:
        lines += ["", "never analysed, by platform and publication month:"]
        for (platform, month), count in sorted(months.items()):
            lines.append(f"  {platform} {month}: {count}")
    return "\n".join(lines)


def read_frame(uri: str, database: str, project_id: str) -> tuple[list[dict], set[str]]:
    """Read the ready frame and the analysed URLs. Read-only by construction."""
    from pymongo import MongoClient

    with MongoClient(uri) as client:
        db = client[database]
        records = list(
            db[f"{project_id}__records"].find(
                {"project_id": project_id, "handoff.status": "ready"},
                {
                    "source_url": 1,
                    "source.platform": 1,
                    "handoff.source_priority": 1,
                    "handoff.published_at": 1,
                    "_id": 0,
                },
            )
        )
        result_rows = [
            row
            for row in db[f"{project_id}__analysis_results"].find(
                {"project_id": project_id},
                {"source_url": 1, "generation_fingerprint": 1, "created_at": 1, "_id": 0},
            )
            if row.get("source_url")
        ]
    analysed = {row["source_url"] for row in result_rows}
    return records, analysed, result_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit the AI26 ready frame against results (#429) and current-generation "
        "coverage (#767)."
    )
    parser.add_argument("--project-id", default=os.getenv("LACLAUGPT_PROJECT_ID", "ai26"))
    parser.add_argument("--database", default=os.getenv("LACLAUGPT_MONGODB_DATABASE", ""))
    parser.add_argument("--uri-env", default="LACLAUGPT_MONGODB_URI")
    parser.add_argument(
        "--fail-under",
        type=float,
        default=DEFAULT_FAIL_UNDER,
        help="exit 1 when a non-closed platform's analysed share is below this",
    )
    parser.add_argument(
        "--no-generation",
        action="store_true",
        help="report only the #429 'analysed at all' view, without the #767 coverage columns",
    )
    parser.add_argument(
        "--current-fingerprint",
        default="",
        help="generation_fingerprint of the running settings; default: the newest stored row's",
    )
    parser.add_argument(
        "--fail-under-current",
        type=float,
        default=None,
        help="exit 1 when a non-closed platform's current-generation share is below this",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    uri = (os.getenv(args.uri_env) or "").strip()
    database = (args.database or "").strip()
    if not uri or not database:
        print(
            f"missing store configuration: set {args.uri_env} and LACLAUGPT_MONGODB_DATABASE",
            file=sys.stderr,
        )
        return 2
    try:
        records, analysed, result_rows = read_frame(uri, database, args.project_id)
    except Exception as exc:  # noqa: BLE001 - the report must say why it could not read the store
        print(f"cannot read the store: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    current_urls: set[str] | None = None
    if not args.no_generation:
        current = args.current_fingerprint.strip() or newest_fingerprint(result_rows)
        current_urls = {
            row["source_url"]
            for row in result_rows
            if str(row.get("generation_fingerprint") or "") == current
        }
    report = audit(records, analysed, current_urls)
    problems = verdict(
        report, fail_under=args.fail_under, fail_under_current=args.fail_under_current
    )
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    elif problems:
        print(render(report))
        print("\nbehind:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
    else:
        print(render(report))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
