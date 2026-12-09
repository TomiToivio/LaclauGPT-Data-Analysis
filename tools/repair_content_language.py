#!/usr/bin/env python3
"""Fill a blank AI26 result ``content.language`` from a language the record already carries (#816).

The results ledger stores a snapshot of the record it analysed. Two populations end up blank:

1. the record knew the language but only on ``source.language`` — the snapshot was built from an
   inconsistent record, so the result carries no content language even though nothing about its
   text is unknown;
2. the snapshot was taken before Collection backfilled the record, so the result is blank while
   ``ai26__records`` knows the language today.

This tool copies an existing decision; it never detects a language and never writes an inference.
If both the result and the record are blank, the row stays blank — that class (TikTok and
Instagram, issue TomiToivio/LaclauGPT-Data-Collection#705) needs a capture-path decision, not a
copy.

Every repaired result records its own provenance at the document's top level, outside the
canonical record (which forbids undeclared keys):

    result.content.language            the language the record already carried
    language_repair.at                 when this tool wrote it
    language_repair.from               "result.source.language" or "records.source.language"
    language_repair.previous           the value it replaced, so the write is reversible

**Privacy:** counts, platforms and field names only. No URL, text or author is printed.

Usage:
    python tools/repair_content_language.py                    # dry run, whole collection
    python tools/repair_content_language.py --limit 200         # dry run, bounded
    python tools/repair_content_language.py --apply             # write

Exit status: 0 measured (dry run or applied), 2 on a usage error.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
from typing import Any, Iterable, Mapping

DEFAULT_RESULTS = "ai26__analysis_results"
DEFAULT_RECORDS = "ai26__records"
BLANK = {"$in": [None, ""]}

PROJECTION = {
    "_id": 1,
    "project_id": 1,
    "source_url": 1,
    "result.source.platform": 1,
    "result.source.language": 1,
    "result.content.language": 1,
    "result.content.translated_text": 1,
}


def blank_query() -> dict[str, Any]:
    """Results whose content language is blank and whose stored text is not a translation."""
    return {
        "result.content.language": BLANK,
        "result.content.translated_text": BLANK,
    }


def language_of(section: Mapping[str, Any] | None) -> str:
    """A trimmed language tag, or an empty string when the field is absent, null or blank."""
    if not isinstance(section, Mapping):
        return ""
    return str(section.get("language") or "").strip()


def resolve_tag(result: Mapping[str, Any], record: Mapping[str, Any] | None) -> tuple[str, str]:
    """Return ``(tag, origin)``: the language this row already carries, and where it came from.

    ``origin`` is ``already_labelled`` when the result needs nothing, ``result.source.language`` or
    ``records.source.language`` when a copy is available, and ``unknown`` when there is nothing to
    copy. Only the last case stays blank.
    """
    content_tag = language_of(result.get("content"))
    if content_tag:
        return content_tag, "already_labelled"
    source_tag = language_of(result.get("source"))
    if source_tag:
        return source_tag, "result.source.language"
    record_tag = language_of((record or {}).get("source"))
    if record_tag:
        return record_tag, "records.source.language"
    return "", "unknown"


def platform_of(result: Mapping[str, Any]) -> str:
    source = result.get("source")
    return str((source or {}).get("platform") or "") if isinstance(source, Mapping) else ""


def record_languages(
    documents: Iterable[Mapping[str, Any]],
) -> dict[tuple[str, str], Mapping[str, Any]]:
    """Index record documents by ``(project_id, source_url)`` so one lookup serves a batch."""
    index: dict[tuple[str, str], Mapping[str, Any]] = {}
    for document in documents:
        key = (str(document.get("project_id") or ""), str(document.get("source_url") or ""))
        index[key] = document
    return index


def summarise(rows: Iterable[tuple[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """Count the plan by origin and by platform; never by identity."""
    by_origin: Counter = Counter()
    by_platform: Counter = Counter()
    unknown_platforms: Counter = Counter()
    for origin, result in rows:
        by_origin[origin] += 1
        if origin == "unknown":
            unknown_platforms[platform_of(result)] += 1
        else:
            by_platform[platform_of(result)] += 1
    return {
        "by_origin": dict(sorted(by_origin.items(), key=lambda item: -item[1])),
        "repairable_by_platform": dict(sorted(by_platform.items(), key=lambda item: -item[1])),
        "still_unknown_by_platform": dict(
            sorted(unknown_platforms.items(), key=lambda item: -item[1])
        ),
    }


def run(
    *,
    apply: bool,
    limit: int | None,
    database: str | None,
    results_name: str,
    records_name: str,
    max_time_ms: int,
) -> int:
    import os

    from pymongo import MongoClient, UpdateOne

    uri = os.environ.get("LACLAUGPT_MONGODB_URI") or os.environ.get("LACLAUGPT_MONGO_URI")
    if not uri:
        raise SystemExit("set LACLAUGPT_MONGODB_URI")
    database = database or os.environ.get("LACLAUGPT_MONGODB_DATABASE") or "spectacleScraper"
    db = MongoClient(uri, serverSelectionTimeoutMS=15000)[database]
    results = db[results_name]
    records = db[records_name]
    print(f"database: {database} | results: {results.name} | records: {records.name}")

    query = blank_query()
    cursor = results.find(query, PROJECTION).max_time_ms(max_time_ms)
    if limit:
        cursor = cursor.limit(limit)

    documents = list(cursor)
    print(f"blank results read: {len(documents)}")
    # One records query for the whole batch instead of one per document: the ledger is read, not
    # scanned, and the batch stays inside maxTimeMS.
    missing = [
        str(document.get("source_url") or "")
        for document in documents
        if not language_of(document.get("result", {}).get("source"))
    ]
    record_index = (
        record_languages(
            records.find(
                {"source_url": {"$in": [url for url in missing if url]}},
                {"_id": 0, "project_id": 1, "source_url": 1, "source.language": 1},
            ).max_time_ms(max_time_ms)
        )
        if missing
        else {}
    )

    plan: list[tuple[Mapping[str, Any], str, str]] = []
    rows: list[tuple[str, Mapping[str, Any]]] = []
    for document in documents:
        result = document.get("result") or {}
        key = (str(document.get("project_id") or ""), str(document.get("source_url") or ""))
        tag, origin = resolve_tag(result, record_index.get(key))
        rows.append((origin, result))
        if origin in {"result.source.language", "records.source.language"}:
            plan.append((document, tag, origin))

    summary = summarise(rows)
    for name, values in summary.items():
        print(f"  {name}: {values}")

    if not apply:
        print("DRY RUN. Re-run with --apply to write the copies.")
        return 0

    now = datetime.now(UTC)
    operations = [
        UpdateOne(
            {"_id": document["_id"], "result.content.language": BLANK},
            {
                "$set": {
                    "result.content.language": tag,
                    "language_repair": {
                        "at": now,
                        "from": origin,
                        "previous": str(
                            (document.get("result") or {}).get("content", {}).get("language") or ""
                        ),
                    },
                }
            },
        )
        for document, tag, origin in plan
    ]
    written = 0
    for start in range(0, len(operations), 500):
        written += results.bulk_write(operations[start : start + 500], ordered=False).modified_count
    print(f"written: {written}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy a known source language into a blank result content.language (#816)"
    )
    parser.add_argument("--apply", action="store_true", help="write the copies")
    parser.add_argument("--limit", type=int, default=None, help="inspect at most N results")
    parser.add_argument("--database", default=None)
    parser.add_argument("--collection", default=DEFAULT_RESULTS)
    parser.add_argument("--records", default=DEFAULT_RECORDS)
    parser.add_argument("--max-time-ms", type=int, default=120_000)
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        print("--limit must be at least 1")
        return 2
    return run(
        apply=args.apply,
        limit=args.limit,
        database=args.database,
        results_name=args.collection,
        records_name=args.records,
        max_time_ms=args.max_time_ms,
    )


if __name__ == "__main__":
    raise SystemExit(main())
