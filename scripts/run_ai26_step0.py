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
    if not args.reclassify:
        # Everything with a decision under the current rubric is done. Items whose last attempt
        # failed stay in the candidate set, which is what makes retry automatic.
        query["$or"] = [
            {"relevance": {"$exists": False}},
            {"relevance.status": {"$ne": "decided"}},
            {"relevance.rubric_version": {"$ne": RUBRIC_VERSION}},
        ]
    cursor = collection.find(
        query,
        {
            "content": 1,
            "source": 1,
            "source_url": 1,
            "source_native_ids": 1,
            "arena": 1,
            "handoff": 1,
            "relevance": 1,
            "project_id": 1,
        },
    )
    if args.limit:
        cursor = cursor.limit(args.limit)
    return list(cursor)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", default="ai26")
    parser.add_argument("--platform", action="append", help="restrict to these platforms")
    parser.add_argument("--since", help="publication date lower bound (ISO)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--apply", action="store_true", help="write decisions to the store")
    parser.add_argument("--reclassify", action="store_true", help="re-decide already-decided items")
    parser.add_argument("--host", default=None, help="Ollama host (default LACLAUGPT_STEP0_HOST)")
    parser.add_argument("--model", default=None, help="decision model (default d3:4b)")
    parser.add_argument("--max-state-chars", type=int, default=9_000)
    parser.add_argument("--chunk-chars", type=int, default=4_000)
    parser.add_argument("--show", type=int, default=0, help="print up to N decisions")
    parser.add_argument(
        "--check",
        action="store_true",
        help="check the model catalogue and /v1/systemone without reading Mongo or classifying",
    )
    args = parser.parse_args(argv)

    gate = RelevanceGate(
        host=args.host,
        model=args.model,
        max_state_chars=args.max_state_chars,
        chunk_chars=args.chunk_chars,
    )
    if args.check:
        status = gate.preflight()
        print(json.dumps({"step0": status.to_dict()}, ensure_ascii=False))
        return 0 if status.available else 2

    collection = _collection()
    records = _candidates(collection, args)
    if not records:
        print(json.dumps({"summary": {"candidates": 0, "note": "nothing to decide"}}))
        return 0

    decisions: list[RelevanceDecision] = []
    elapsed: list[float] = []
    written = 0
    failures: list[dict[str, str]] = []
    printed = 0

    for record in records:
        if not args.reclassify and not needs_decision(record):
            continue
        decision, seconds = timed_classify(gate, record)
        decisions.append(decision)
        elapsed.append(seconds)
        record_id = str(
            record.get("source_url") or (record.get("source_native_ids") or {}).get("document_id")
        )
        if decision.status == "failed":
            failures.append({"id": record_id, "error": decision.error})
        if args.show and printed < args.show:
            printed += 1
            print(
                json.dumps(
                    {
                        "id": record_id,
                        "label": decision.label or "PENDING",
                        "confidence": round(decision.confidence, 4),
                        "seconds": round(seconds, 2),
                        "status": decision.status,
                        "error": decision.error[:120],
                    },
                    ensure_ascii=False,
                )
            )
        if args.apply:
            collection.update_one(
                {"_id": record["_id"]},
                {
                    "$set": {
                        "relevance": decision.to_document(),
                        "handoff": enforce(record, decision),
                    }
                },
            )
            written += 1

    summary = {
        **summarise(decisions),
        "candidates": len(records),
        "written": written,
        "rubric_version": RUBRIC_VERSION,
        "model": gate.model,
        "host": gate.host,
        "seconds_total": round(sum(elapsed), 1),
        "seconds_mean": round(sum(elapsed) / max(1, len(elapsed)), 2),
        "applied": bool(args.apply),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "failures": failures[:10],
    }
    print(json.dumps({"summary": summary}, ensure_ascii=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
