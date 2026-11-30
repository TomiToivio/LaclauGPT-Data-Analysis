#!/usr/bin/env python3
"""Audit AI26 Step 0 with the exact worker classifier. Read-only, bounded by default."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laclaugpt_data_analysis.ai26_relevance import classify  # noqa: E402
from laclaugpt_data_analysis.canonical import CanonicalRecord  # noqa: E402
from laclaugpt_data_analysis.llm.decision import OllamaDecisionProvider  # noqa: E402
from laclaugpt_data_analysis.schema_version import preserve_undeclared_source_keys  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--host", default=os.environ.get("LACLAUGPT_STEP0_HOST", ""))
    parser.add_argument("--platform", action="append")
    parser.add_argument("--since")
    parser.add_argument("--show", type=int, default=0)
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be positive")
    from pymongo import MongoClient

    uri = os.environ.get("LACLAUGPT_MONGODB_URI")
    database = os.environ.get("LACLAUGPT_MONGODB_DATABASE")
    if not uri or not database:
        parser.error("MongoDB URI and database are required")
    provider = OllamaDecisionProvider(args.host)
    query = {"project_id": "ai26"}
    if args.platform:
        query["source.platform"] = {"$in": args.platform}
    if args.since:
        query["source.created_at"] = {"$gte": args.since}
    counts = {"relevant": 0, "non_relevant": 0, "failed": 0, "needs_review": 0}
    with MongoClient(uri) as client:
        records = client[database]["ai26__records"].find(query).limit(args.limit)
        for i, row in enumerate(records):
            try:
                clean = {k: v for k, v in row.items() if k in CanonicalRecord.model_fields}
                record = CanonicalRecord.model_validate(preserve_undeclared_source_keys(clean))
                decision = classify(record, provider)
            except Exception:
                counts["failed"] += 1
                continue
            counts[decision["label"]] += 1
            counts["needs_review"] += int(decision["needs_review"])
            if i < args.show:
                print(json.dumps({"source_url": record.source_url, **decision}, default=str))
    print(json.dumps({"summary": counts, "applied": False}))
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
