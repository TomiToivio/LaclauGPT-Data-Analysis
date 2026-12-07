#!/usr/bin/env python3
"""Repair epoch-unit damage in the AI26 analysis-failure collection (issue #763, item 3).

Measured against the live collection on 2026-12-07: **1,676 of 1,939** failure documents store
``created_at`` as a *float* and only 263 as a BSON date. A float second-count such as ``1789976466.98``
renders as **1970-01-21** in any reader that assumes milliseconds — which is the "unusable timestamp" in
the issue. A query for datetimes before 2000 therefore finds **zero** damaged rows while 1,676 sit there:
the silent no-op this tool exists to avoid, and one that running it against the real data exposed.

The repair is deliberately conservative:

* numeric values are converted to a timezone-aware datetime by their own magnitude (seconds ~1e9,
  milliseconds ~1e12); anything outside those bands is reported, not rewritten;
* datetimes before 2000 are rebuilt as the inverse of the millisecond bug, and only if the result lands
  in a plausible research window (2020-01-01 .. now+1d);
* **dry-run by default**, ``--limit`` bounded, idempotent — a repaired row no longer matches either
  selector — and auditable, because the original value is preserved beside the repair;
* one collection, the one you name.

Usage:
    python tools/repair_failure_timestamps.py --dry-run
    python tools/repair_failure_timestamps.py --apply --limit 500
    python tools/repair_failure_timestamps.py --apply --collection ai26__analysis_failures

Connection comes from the same environment as the other tools: ``LACLAUGPT_MONGODB_URI`` and
``LACLAUGPT_MONGODB_DATABASE``, or an env file via ``--env-file``.
"""

from __future__ import annotations

import argparse
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

#: A datetime before this is not a research timestamp; it is damaged.
SUSPECT_BEFORE = datetime(2000, 1, 1, tzinfo=timezone.utc)
#: A rebuilt value outside this window is not trusted, and the document is reported instead.
PLAUSIBLE_AFTER = datetime(2020, 1, 1, tzinfo=timezone.utc)
#: Magnitude bands for a raw numeric timestamp.
SECONDS_BAND = (1e9, 1e11)
MILLIS_BAND = (1e12, 1e14)


def load_env(path: str) -> None:
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"').strip("'")


def normalise_created_at(value: Any, *, now: datetime | None = None) -> tuple[datetime | None, str]:
    """Return ``(repaired, kind)``; ``repaired`` is ``None`` when the value must be left alone.

    ``kind`` is a short label for the report, so an operator can see *which* damage they have rather
    than one opaque count.
    """
    now = now or datetime.now(timezone.utc)

    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value >= SUSPECT_BEFORE:
            return None, "already-valid"
        # A datetime in the epoch band means the original second-count was read as milliseconds.
        seconds = value.timestamp() * 1000.0
        try:
            rebuilt = datetime.fromtimestamp(seconds, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None, "datetime-implausible"
        if not (PLAUSIBLE_AFTER <= rebuilt <= now + timedelta(days=1)):
            return None, "datetime-implausible"
        return rebuilt, "datetime-from-millis-misread"

    if isinstance(value, bool):  # bool is an int subclass; never a timestamp
        return None, "not-a-timestamp"
    if isinstance(value, int | float):
        magnitude = float(value)
        low, high = SECONDS_BAND
        if low <= magnitude < high:
            candidate, kind = magnitude, "numeric-seconds"
        else:
            low, high = MILLIS_BAND
            if low <= magnitude < high:
                candidate, kind = magnitude / 1000.0, "numeric-millis"
            else:
                return None, "numeric-out-of-band"
        try:
            repaired = datetime.fromtimestamp(candidate, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None, "numeric-implausible"
        if not (PLAUSIBLE_AFTER <= repaired <= now + timedelta(days=1)):
            return None, "numeric-implausible"
        return repaired, kind

    return None, "not-a-timestamp"


def damaged_selector() -> dict[str, Any]:
    """Both damage shapes: a legacy datetime, and a raw numeric stored where a date belongs."""
    return {
        "$or": [
            {"created_at": {"$lt": SUSPECT_BEFORE}},
            {"created_at": {"$type": ["double", "int", "long"]}},
        ]
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", default="ai26__analysis_failures")
    parser.add_argument("--limit", type=int, default=1000, help="maximum documents to examine")
    parser.add_argument("--apply", action="store_true", help="write the repair (default: dry run)")
    parser.add_argument("--dry-run", action="store_true", help="explicit dry run (the default)")
    parser.add_argument("--env-file", default=os.environ.get("AI26_ENV"))
    parser.add_argument("--by-month", action="store_true", help="print the repaired rows per month")
    args = parser.parse_args(argv)
    apply_changes = args.apply and not args.dry_run

    if args.env_file and Path(args.env_file).is_file():
        load_env(args.env_file)

    uri = os.environ.get("LACLAUGPT_MONGODB_URI")
    if not uri:
        print("ERROR: LACLAUGPT_MONGODB_URI is not set and no --env-file provided", flush=True)
        return 2

    from pymongo import MongoClient

    db = MongoClient(uri, serverSelectionTimeoutMS=8000)[
        os.environ.get("LACLAUGPT_MONGODB_DATABASE", "laclaugpt")
    ]
    collection = db[args.collection]

    total_docs = collection.estimated_document_count()
    suspect = collection.count_documents(damaged_selector())
    print(
        f"collection={args.collection} total={total_docs} damaged={suspect} limit={args.limit}",
        flush=True,
    )

    repaired = 0
    kinds: Counter[str] = Counter()
    by_month: Counter[str] = Counter()
    for doc in collection.find(damaged_selector()).limit(max(args.limit, 0)):
        original = doc.get("created_at")
        rebuilt, kind = normalise_created_at(original)
        kinds[kind] += 1
        if rebuilt is None:
            if kind != "already-valid":
                print(f"  SKIP _id={doc.get('_id')} created_at={original!r} ({kind})")
            continue
        repaired += 1
        by_month[rebuilt.strftime("%Y-%m")] += 1
        if apply_changes:
            collection.update_one(
                {"_id": doc["_id"]},
                {
                    "$set": {
                        "created_at": rebuilt,
                        "created_at_repaired_from": original,
                        "created_at_repaired_at": datetime.now(timezone.utc),
                        "created_at_repaired_by": "tools/repair_failure_timestamps.py#763",
                    }
                },
            )

    mode = "APPLIED" if apply_changes else "DRY RUN (nothing written)"
    print(f"\n{mode}: repairable={repaired} examined={sum(kinds.values())}")
    print("by kind:", dict(sorted(kinds.items())))
    if args.by_month and by_month:
        print("repairable by month:")
        for month, count in sorted(by_month.items()):
            print(f"  {month}: {count}")
    if not apply_changes and repaired:
        print("\nRe-run with --apply to write the repair.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
