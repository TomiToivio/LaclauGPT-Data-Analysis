#!/usr/bin/env python3
"""Repair epoch-unit damage in the AI26 analysis-failure collection (issue #763, item 3).

Some failure documents carry ``created_at`` around 1970-01-21. That is the signature of a value that was
already in **seconds** being stored where **milliseconds** are expected: 1.79e9 read as milliseconds
lands 20 days after 1970.

The repair is deliberately conservative:

* it only looks at documents whose ``created_at`` is before 2000, so a correct document is never touched;
* it only accepts a rebuilt timestamp that lands in a plausible research window (2020-01-01 .. now+1d),
  so a genuinely corrupt value is reported instead of rewritten;
* it is **dry-run by default**, bounded by ``--limit``, and idempotent — a repaired document no longer
  matches the query, so a second run is a no-op;
* it writes ``created_at_repaired_from``/``_at`` so the change is auditable rather than invisible;
* it touches exactly one collection, the one you name.

Usage:
    python tools/repair_failure_timestamps.py --dry-run          # default; reports only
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

#: Anything before this is not a research timestamp; it is damaged.
SUSPECT_BEFORE = datetime(2000, 1, 1, tzinfo=timezone.utc)
#: A rebuilt value outside this window is not trusted, and the document is reported instead.
PLAUSIBLE_AFTER = datetime(2020, 1, 1, tzinfo=timezone.utc)


def load_env(path: str) -> None:
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"').strip("'")


def rebuild_timestamp(value: Any, *, now: datetime | None = None) -> datetime | None:
    """Return the plausible repaired timestamp, or ``None`` if this value should not be rewritten.

    The transformation is the inverse of the bug: the stored value is read back as a millisecond
    quantity, giving the original second count, which is then interpreted as seconds.
    """
    now = now or datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    if value >= SUSPECT_BEFORE:
        return None
    original_seconds = value.timestamp() * 1000.0
    try:
        rebuilt = datetime.fromtimestamp(original_seconds, timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    if not (PLAUSIBLE_AFTER <= rebuilt <= now + timedelta(days=1)):
        return None
    return rebuilt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", default="ai26__analysis_failures")
    parser.add_argument("--limit", type=int, default=1000, help="maximum documents to examine")
    parser.add_argument("--apply", action="store_true", help="write the repair (default: dry run)")
    parser.add_argument("--dry-run", action="store_true", help="explicit dry run (the default)")
    parser.add_argument("--env-file", default=os.environ.get("AI26_ENV"))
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

    suspect = collection.count_documents({"created_at": {"$lt": SUSPECT_BEFORE}})
    print(f"collection={args.collection} suspect_total={suspect} limit={args.limit}")

    repaired = 0
    implausible = 0
    by_month: Counter[str] = Counter()
    for doc in collection.find({"created_at": {"$lt": SUSPECT_BEFORE}}).limit(max(args.limit, 0)):
        original = doc.get("created_at")
        rebuilt = rebuild_timestamp(original)
        if rebuilt is None:
            implausible += 1
            print(f"  SKIP _id={doc.get('_id')} created_at={original!r} (no plausible rebuild)")
            continue
        by_month[rebuilt.strftime("%Y-%m")] += 1
        repaired += 1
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
    print(f"\n{mode}: repairable={repaired} implausible={implausible}")
    if by_month:
        print("repairable by month:")
        for month, count in sorted(by_month.items()):
            print(f"  {month}: {count}")
    if not apply_changes and repaired:
        print("\nRe-run with --apply to write the repair.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
