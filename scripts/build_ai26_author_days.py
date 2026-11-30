#!/usr/bin/env python3
"""Materialise AI26 AUTHOR/DAY documents from the stored posts (issue #594).

The raw posts stay exactly where Collection put them. This builds the derived Analysis input: one
document per (project, platform, platform account, calendar day), versioned and content-addressed so
that a re-run with no new posts is a no-op, a late post is a new version of the same document rather
than a second document, and nothing is ever counted twice.

    python scripts/build_ai26_author_days.py --since 2026-11-01 --until 2026-11-08
    python scripts/build_ai26_author_days.py --since 2026-11-01 --until 2026-11-08 --apply

Dry run by default. Text only: no media is fetched, no object storage is involved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laclaugpt_data_analysis.author_day import (  # noqa: E402
    SHORT_MESSAGE_PLATFORMS,
    build_author_days,
    parse_timestamp,
    summarise,
)
from laclaugpt_data_analysis.author_day_store import publish_revision  # noqa: E402

RECORDS_COLLECTION = "ai26__records"
AUTHOR_DAY_COLLECTION = "ai26__author_day"


def _client():
    from pymongo import MongoClient

    uri = os.environ.get("LACLAUGPT_MONGODB_URI")
    database = os.environ.get("LACLAUGPT_MONGODB_DATABASE")
    if not uri or not database:
        raise SystemExit("LACLAUGPT_MONGODB_URI and LACLAUGPT_MONGODB_DATABASE must be set")
    return MongoClient(uri), database


def _query(args: argparse.Namespace) -> dict[str, Any]:
    query: dict[str, Any] = {
        "source.platform": {"$in": sorted(args.platform or SHORT_MESSAGE_PLATFORMS)},
        "project_id": args.project_id,
    }
    published = {}
    if args.since:
        published["$gte"] = args.since
    if args.until:
        published["$lt"] = args.until
    if published:
        query["source.created_at"] = published
    return query


def persist_revision(collection, payload: dict, existing: dict | None) -> None:
    """Compare-and-set the current document; a competing build must retry from source."""
    if existing is None:
        # A unique index on id prevents a concurrent first insert.
        collection.insert_one(payload)
        return
    predicate = {
        "id": payload["id"],
        "version": existing.get("version"),
        "payload_hash": existing.get("payload_hash"),
        "snapshot_started_at": existing.get("snapshot_started_at"),
    }
    result = collection.update_one(predicate, {"$set": payload})
    if result.matched_count != 1:
        raise RuntimeError("author-day revision changed; rebuild from source")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", default="ai26")
    parser.add_argument("--collection", default=RECORDS_COLLECTION)
    parser.add_argument("--output", default=AUTHOR_DAY_COLLECTION)
    parser.add_argument("--since", help="publication date lower bound, ISO date (inclusive)")
    parser.add_argument("--until", help="publication date upper bound, ISO date (exclusive)")
    parser.add_argument("--platform", action="append", help="platform to include (repeatable)")
    parser.add_argument("--timezone", default="UTC", help="timezone that cuts the calendar day")
    parser.add_argument("--max-chars", type=int, default=12_000, help="0 disables chunking")
    parser.add_argument("--min-posts", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0, help="read at most N records (0: no cap)")
    parser.add_argument("--apply", action="store_true", help="write the derived documents")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.apply and args.limit:
        parser.error("--limit is a dry-run option; partial groups cannot replace current revisions")
    snapshot_started = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    client, database = _client()
    db = client[database]
    if args.apply:
        db[args.output].create_index("id", unique=True)
    cursor = db[args.collection].find(
        _query(args),
        {
            "content": 1,
            "source": 1,
            "source_url": 1,
            "source_native_ids": 1,
            "project_id": 1,
            "arena": 1,
            "handoff": 1,
        },
    )
    if args.limit:
        cursor = cursor.limit(args.limit)
    records = list(cursor)

    documents = build_author_days(
        records, timezone_name=args.timezone, max_chars=args.max_chars, min_posts=args.min_posts
    )
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    inserted = updated = unchanged = 0
    contended = 0
    failures: list[dict[str, str]] = []
    for document in documents:
        payload = document.to_document(max_chars=args.max_chars)
        payload["built_at"] = now
        payload["snapshot_started_at"] = snapshot_started
        # The skip test has to cover the whole derived document, not just the posts: a change in how
        # eligibility is computed must reach documents that already exist. Volatile fields are
        # excluded, because they change on every run by definition.
        payload_hash = hashlib.sha256(
            json.dumps(
                {
                    key: value
                    for key, value in payload.items()
                    if key not in {"built_at", "snapshot_started_at", "version", "supersedes"}
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        payload["payload_hash"] = payload_hash
        existing = db[args.output].find_one(
            {"id": payload["id"]},
            {"content_hash": 1, "version": 1, "payload_hash": 1, "snapshot_started_at": 1},
        )
        # Unchanged means "the same posts produced the same document with the same builder". A new
        # builder version must still rewrite the document, otherwise a field added to the shape would
        # silently never reach documents that already exist.
        if (
            existing
            and existing.get("snapshot_started_at")
            and (
                parse_timestamp(existing["snapshot_started_at"]) > parse_timestamp(snapshot_started)
            )
        ):
            failures.append({"id": payload["id"], "error": "newer source build already published"})
            continue
        if existing and existing.get("payload_hash") == payload_hash:
            if args.apply:
                # Advance the observation fence without generating a new semantic revision.
                try:
                    persist_revision(
                        db[args.output],
                        {"id": payload["id"], "snapshot_started_at": snapshot_started},
                        existing,
                    )
                except Exception as exc:  # noqa: BLE001
                    failures.append({"id": payload["id"], "error": f"{type(exc).__name__}: {exc}"})
                    continue
            unchanged += 1
            continue
        payload["supersedes"] = (existing or {}).get("content_hash", "")
        # Compare-and-set on the revision we read, not on the one we hope is there. Two builders that read
        # the same version cannot both advance it, and a slow builder holding an older view cannot
        # overwrite a newer document (#594).
        expected = int((existing or {}).get("version", 0))
        if args.apply:
            try:
                published = publish_revision(db[args.output], payload, expected_version=expected)
            except Exception as exc:  # noqa: BLE001 - one bad document must not stop the batch
                failures.append({"id": payload["id"], "error": f"{type(exc).__name__}: {exc}"})
                continue
            if not published.written:
                # Either the same content was already stored, or another writer advanced the document
                # while this one was building it. Neither is a reason to overwrite.
                contended += 1
                continue
            payload["version"] = published.version
        else:
            payload["version"] = expected + 1
        if existing:
            updated += 1
        else:
            inserted += 1

    summary = {
        "records_read": len(records),
        "author_days": len(documents),
        **summarise(documents),
        "to_insert": inserted,
        "to_update": updated,
        "unchanged": unchanged,
        "contended": contended,
        "failures": failures,
        "applied": bool(args.apply),
        "timezone": args.timezone,
        "max_chars": args.max_chars,
    }
    summary["job_reduction"] = (
        round(1 - summary["author_days"] / summary["posts"], 3) if summary["posts"] else 0.0
    )
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(f"records read        {summary['records_read']}")
        print(
            f"posts               {summary['posts']}  (own {summary['own_posts']}, "
            f"amplification {summary['amplification_posts']})"
        )
        print(
            f"author-days         {summary['author_days']}  "
            f"(singleton days {summary['singleton_days']}, chunks {summary['chunks']})"
        )
        print(f"characters          {summary['characters']}")
        print(
            f"job reduction       {summary['job_reduction'] * 100:.1f}% "
            f"(one job per author-day instead of one per post)"
        )
        print(f"pending writes      insert {inserted}, update {updated}, unchanged {unchanged}")
        if not args.apply:
            print("dry run: nothing written (add --apply)")
        for failure in failures[:5]:
            print(f"  FAILED {failure['id']}: {failure['error']}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
