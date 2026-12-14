"""Build `analysis/run.py` items from real AI26 canonical records.

Why this exists
---------------
The documented NooPunk AI26 analysis path is `analysis/run.py`, whose CLI takes a
JSON list of source items (`source_id`, `project_id`, `text`, `title`,
`language`). The corpus, however, lives in MongoDB as canonical records
(`ai26__records`) with a different shape: the text is under `content.text`, the
stable identity is `source_url`, and `project_id` sits beside them.

Without a mapping, the only way to drive the documented path is to hand-copy
corpus text into a JSON file. That is how a "documented" run turns into an
unattributed paste: the item no longer says which record it came from, a
truncation is invisible, and two operators get different files for the same
question. This module maps one canonical record to one item so the provenance
travels with the text.

Read-only by construction
-------------------------
This module never writes to the corpus. It opens the collection with `find`,
projects the fields it needs, and writes only the items file the operator asked
for. Media records are skipped by default: `analysis/run.py` reads local media
paths, which a Mongo reference is not, and a text-only item makes the bounded
canary mean what it says.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

#: Below this, the source is a stub (a headline, a link, "see thread") and an
#: analysis of it would describe the stub rather than the discourse. The number
#: is a floor for "there is something to analyse", not a quality judgement.
MIN_TEXT_CHARS = 400

#: Above this, one item is a whole article and a batch of them is a long paid
#: run. Records this long are skipped rather than truncated: `text` is the
#: source's own words and must survive unchanged (see `SourceItem`), so cutting
#: it would silently analyse a different document than the one named.
MAX_TEXT_CHARS = 20_000

DEFAULT_COLLECTION = "ai26__records"
DEFAULT_PROJECT_ID = "ai26"


def item_from_record(
    document: dict[str, Any],
    *,
    min_chars: int = MIN_TEXT_CHARS,
    max_chars: int = MAX_TEXT_CHARS,
    require_text_only: bool = True,
) -> dict[str, Any] | None:
    """Map one canonical AI26 record to one `analysis/run.py` item.

    Returns ``None`` when the record cannot honestly stand as an item: no stable
    identity, too little text to analyse, more text than the batch budget
    allows, or media that only the worker pipeline can stage. A skipped record
    is reported by the caller's counter rather than quietly included as an
    empty item.
    """
    content = document.get("content") or {}
    source = document.get("source") or {}

    source_id = str(document.get("source_url") or "").strip()
    if not source_id:
        return None

    text = str(content.get("text") or "").strip()
    if len(text) < min_chars or len(text) > max_chars:
        return None

    if require_text_only and content.get("media_references"):
        # The item schema has `image_path`/`video_path` — local, materialised
        # files. A Mongo media reference is not that, so including the item
        # would claim media the run cannot read.
        return None

    language = str(content.get("language") or source.get("language") or "").strip()
    item: dict[str, Any] = {
        "source_id": source_id,
        "project_id": str(document.get("project_id") or DEFAULT_PROJECT_ID),
        "text": text,
    }
    title = str(content.get("title") or "").strip()
    if title:
        item["title"] = title
    if language:
        item["language"] = language
    return item


def build_items(
    documents: Iterable[dict[str, Any]],
    *,
    limit: int,
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Take up to ``limit`` usable items from ``documents``, without duplicates.

    Deduplication is on ``source_id`` because it is the identity the corpus and
    the analysis store both key on; two documents that share it are the same
    item seen twice (a re-collect), not two findings.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for document in documents:
        item = item_from_record(document, **kwargs)
        if item is None or item["source_id"] in seen:
            continue
        seen.add(item["source_id"])
        items.append(item)
        if len(items) >= limit:
            break
    return items


#: The unified topical tags (#324). One tag at a time: the owner's export rule is that a view shows a single
#: tag (all AI content, all Finnish content), never a pooled set whose denominators nobody can state.
VALID_TAGS: tuple[str, ...] = ("AI", "HU", "BR", "KE", "VE", "FI", "EU")


def iter_records(collection: Any, *, scan: int, tag: str | None = None) -> Iterator[dict[str, Any]]:
    """Yield at most ``scan`` candidate records, newest first, optionally restricted to one tag.

    Newest first because a bounded canary should exercise recent corpus shape;
    a fixed scan window also keeps the read cost predictable on a 28k-document
    collection.

    ``tag`` restricts the scan to records carrying that unified tag. It is applied at the *query*, not after
    the read: filtering in Python after a capped scan would silently shrink the eligible population and make
    "no AI records in the window" indistinguishable from "the AI records were outside the first N".
    """
    if tag is not None and tag not in VALID_TAGS:
        raise ValueError(f"unknown tag {tag!r}; expected one of {', '.join(VALID_TAGS)}")
    now = datetime.now(timezone.utc)
    floor = (now - timedelta(days=7)).isoformat()
    query = {
        "project_id": DEFAULT_PROJECT_ID,
        "collection_id": DEFAULT_PROJECT_ID,
        "handoff.status": "ready",
        "handoff.published_at": {"$gte": floor, "$lte": now.isoformat()},
        "content.media_references.0": {"$exists": False},
    }
    if tag is not None:
        # `tags` is multi-valued: a record may be FI + AI + EU, and each view counts it once.
        query["tags"] = tag
    projection = {"source_url": 1, "project_id": 1, "content": 1, "source": 1}
    cursor = collection.find(query, projection).sort(
        [("handoff.published_at", -1), ("source_url", 1)]
    ).limit(scan)
    yield from cursor


def _write_items(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="items JSON to write")
    parser.add_argument("--limit", type=int, default=3, help="maximum items to emit")
    parser.add_argument("--scan", type=int, default=800, help="records to inspect")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--min-chars", type=int, default=MIN_TEXT_CHARS)
    parser.add_argument("--max-chars", type=int, default=MAX_TEXT_CHARS)
    parser.add_argument(
        "--include-media",
        action="store_true",
        help="keep records with media references (their media will not be readable)",
    )
    parser.add_argument(
        "--tag",
        choices=VALID_TAGS,
        default=None,
        help="restrict the scan to one unified topical tag (#324); omit for the project's own selection",
    )
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    if args.scan < args.limit:
        parser.error("--scan must be at least --limit")

    uri = os.environ.get("LACLAUGPT_MONGODB_URI", "").strip()
    if not uri:
        parser.error("LACLAUGPT_MONGODB_URI is required (the corpus is the source of the items)")
    database = os.environ.get("LACLAUGPT_MONGODB_DATABASE", "").strip() or "laclaugpt"

    try:
        import pymongo
    except ImportError:  # pragma: no cover - depends on the install extra
        parser.error(
            "pymongo is required to read the corpus; install the remote extra "
            "(pip install -e '.[remote]') or pass --items to the wrapper instead"
        )

    client = pymongo.MongoClient(
        uri, serverSelectionTimeoutMS=15_000, appname="laclaugpt-ai26-items"
    )
    try:
        collection = client[database][args.collection]
        scanned = 0
        candidates: list[dict[str, Any]] = []
        for document in iter_records(collection, scan=args.scan, tag=args.tag):
            scanned += 1
            candidates.append(document)
        items = build_items(
            candidates,
            limit=args.limit,
            min_chars=args.min_chars,
            max_chars=args.max_chars,
            require_text_only=not args.include_media,
        )
    finally:
        client.close()

    if not items:
        print(
            f"no usable record in {database}.{args.collection}: scanned {scanned}, "
            f"none with {args.min_chars}-{args.max_chars} characters of text",
            file=__import__("sys").stderr,
        )
        return 1
    _write_items(args.out, items)
    print(f"items: {len(items)} (scanned {scanned}) -> {args.out}")
    for item in items:
        print(f"  {item['project_id']} {item['source_id']} {len(item['text'])} chars")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
