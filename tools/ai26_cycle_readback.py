"""Reconcile analysis-log cycles against stored result rows, in one timezone (#350).

The 17 December acceptance run could not reproduce a previous "matched readback": the log said one number of
completed records per cycle and the store appeared to hold another. Both were right. The analysis log stamps
**local Europe/Helsinki** time and the store's ``created_at`` is **UTC**, so a reader who compares them without
the offset is looking at two different two-hour windows and concludes that work was lost.

This module exists so that comparison is a command rather than a judgement call, and so the trap has a test:

* ``parse_cycles`` turns the log into UTC intervals (the offset is explicit, never inferred from the machine);
* ``reconcile`` compares each cycle's reported ``completed`` with the rows a caller counts inside that interval;
* a mismatch is reported per cycle with the numbers beside each other, and the CLI exits non-zero.

Store access is injected, so the parsing and the comparison are testable without a database.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

#: Winter time in Helsinki. Kept explicit: a machine in another zone must not change the answer silently.
HELSINKI_WINTER = timedelta(hours=2)

START = re.compile(
    r"^\[(?P<ts>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[^\]]*\]\s+AI26 Laskin analysis start"
)
CYCLE = re.compile(
    r"^(?P<ts>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+\s+.*AI26 worker cycle:\s+(?P<counts>\{[^}]*\})"
)


def parse_cycles(text: str, *, local_offset: timedelta = HELSINKI_WINTER) -> list[dict[str, Any]]:
    """Pair every ``analysis start`` with the next ``worker cycle`` line, as UTC intervals.

    A start without a following cycle is dropped rather than guessed at: a cycle that never reported is a
    different fact from a cycle that reported zero.
    """
    starts: list[datetime] = []
    cycles: list[tuple[datetime, dict[str, int]]] = []
    for line in text.splitlines():
        if match := START.match(line):
            starts.append(datetime.fromisoformat(match.group("ts")).replace(tzinfo=timezone.utc))
            continue
        if match := CYCLE.match(line):
            stamp = datetime.fromisoformat(match.group("ts")).replace(tzinfo=timezone.utc)
            counts = {
                str(key): int(value)
                for key, value in ast.literal_eval(match.group("counts")).items()
                if isinstance(value, int)
            }
            cycles.append((stamp, counts))

    paired: list[dict[str, Any]] = []
    for index, start in enumerate(starts):
        # A cycle belongs to the run that started before it and to no other: bounding the search by the next
        # start is what keeps a run with no cycle from stealing its successor's (measured 2026-12-17 - a
        # cursor that only moves forward pairs 123 starts with 119 cycles wrongly and stretches intervals).
        boundary = (
            starts[index + 1]
            if index + 1 < len(starts)
            else datetime.max.replace(tzinfo=timezone.utc)
        )
        following = next((cycle for cycle in cycles if start <= cycle[0] < boundary), None)
        if following is None:
            continue
        stamp, counts = following
        paired.append(
            {
                "start_utc": start - local_offset,
                "end_utc": stamp - local_offset,
                "completed": counts.get("completed", 0),
                "duplicate": counts.get("duplicate", 0),
                "retry": counts.get("retry", 0),
                "claims": counts.get("claims", 0),
            }
        )
    return paired


def reconcile(
    cycles: Sequence[Mapping[str, Any]],
    count_rows: Callable[[datetime, datetime], int],
) -> list[dict[str, Any]]:
    """Compare each cycle's reported ``completed`` with the rows found in its UTC interval."""
    out: list[dict[str, Any]] = []
    for cycle in cycles:
        rows = count_rows(cycle["start_utc"], cycle["end_utc"])
        out.append(
            {
                **cycle,
                "store_rows": rows,
                "delta": rows - cycle["completed"],
                "match": rows == cycle["completed"],
            }
        )
    return out


def render(rows: Sequence[Mapping[str, Any]]) -> str:
    lines = ["cycle_end_utc          log_completed  store_rows  delta  match"]
    for row in rows:
        end = row["end_utc"].strftime("%Y-%m-%dT%H:%M:%SZ")
        lines.append(
            f"{end}  {row['completed']:>13}  {row['store_rows']:>10}  {row['delta']:>5}  "
            f"{'yes' if row['match'] else 'NO'}"
        )
    return "\n".join(lines)


def mongo_counter(uri: str, database: str, collection: str) -> Callable[[datetime, datetime], int]:
    """Row counter for a real store. Imported lazily so the module works without pymongo."""

    from pymongo import MongoClient

    # One client for the whole run: a fresh client per cycle pays a handshake to the store every time and
    # turns a fast comparison into a timeout (measured 2026-12-17 against the production store).
    client = MongoClient(uri, serverSelectionTimeoutMS=8000)
    coll = client[database][collection]

    def count(start: datetime, end: datetime) -> int:
        return coll.count_documents({"created_at": {"$gte": start, "$lte": end}})

    return count


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconcile AI26 analysis cycles with stored rows (#350)"
    )
    parser.add_argument("log", help="analysis log path")
    parser.add_argument("--mongo-uri", default="", help="MongoDB URI; omit to only parse the log")
    parser.add_argument("--database", default="spectacleScraper")
    parser.add_argument("--collection", default="ai26__analysis_results")
    parser.add_argument(
        "--local-offset-hours",
        type=float,
        default=2.0,
        help="offset of the log's clock from UTC (Helsinki winter = 2)",
    )
    args = parser.parse_args(argv)

    with open(args.log, encoding="utf-8", errors="ignore") as handle:
        cycles = parse_cycles(handle.read(), local_offset=timedelta(hours=args.local_offset_hours))
    if not cycles:
        print("no analysis cycles found in the log", file=sys.stderr)
        return 2
    if not args.mongo_uri:
        print(render([{**cycle, "store_rows": -1, "delta": 0, "match": True} for cycle in cycles]))
        return 0

    rows = reconcile(cycles, mongo_counter(args.mongo_uri, args.database, args.collection))
    print(render(rows))
    return 0 if all(row["match"] for row in rows) else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
