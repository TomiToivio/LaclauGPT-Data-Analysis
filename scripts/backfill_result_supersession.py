#!/usr/bin/env python
"""Backfill result supersession (#862): keep one current row per source_url, keep the rest as history.

Dry run by default. ``--apply`` is required to write, because this rewrites a research collection and the only
safe way to run it is to read the counts first.

Usage:
    python scripts/backfill_result_supersession.py --project ai26
    python scripts/backfill_result_supersession.py --project ai26 --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from laclaugpt_data_analysis.task_queue.mongo_store import MongoTaskStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="ai26", help="project_id to repair")
    parser.add_argument("--run-id", default="default", help="run_id scope (rows are run-scoped)")
    parser.add_argument(
        "--collection",
        default=None,
        help="result collection (default: <project>__analysis_results)",
    )
    parser.add_argument(
        "--apply", action="store_true", help="write the marker; without it nothing changes"
    )
    parser.add_argument("--mongo-url", default=os.environ.get("LACLAUGPT_MONGODB_URI", ""))
    parser.add_argument(
        "--database", default=os.environ.get("LACLAUGPT_MONGODB_DATABASE", "laclaugpt")
    )
    args = parser.parse_args(argv)

    if not args.mongo_url:
        print("LACLAUGPT_MONGODB_URI is required (or pass --mongo-url)", file=sys.stderr)
        return 2

    store = MongoTaskStore(
        args.mongo_url,
        database=args.database,
        result_collection=args.collection or f"{args.project}__analysis_results",
        failure_collection=f"{args.project}__analysis_failures",
        project_id=args.project,
        run_id=args.run_id,
    )
    before = {
        "duplicate_sources": store.duplicate_current_count(),
        "current_rows": store.count_current(),
    }
    stats = store.backfill_supersession(dry_run=not args.apply)
    after = {
        "duplicate_sources": store.duplicate_current_count(),
        "current_rows": store.count_current(),
    }
    print(json.dumps({"before": before, "backfill": stats, "after": after}, indent=2))
    if not args.apply:
        print(
            "dry run: nothing written. Re-run with --apply to mark the surplus rows.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
