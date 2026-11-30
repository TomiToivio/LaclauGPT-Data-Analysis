"""AI26 AUTHOR/DAY input preparation; no network or database writes."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

PLATFORMS = {"x": "x", "twitter": "x", "bluesky": "bluesky", "mastodon": "mastodon"}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _time(value: Any) -> datetime:
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("timestamp must have timezone")
    return result.astimezone(timezone.utc)


def aggregate(
    records: list[dict[str, Any]],
    *,
    project: str,
    dataset: str,
    day_timezone: str = "UTC",
    max_chars: int = 12000,
    enabled: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Build derived canonical inputs, leaving raw records untouched.

    Missing stable identity is quarantined, never guessed from an author name.
    Non-short records pass through. Oversize groups remain in the audit for this
    bounded pilot rather than silently dropping evidence.
    """
    if not enabled or project != "ai26":
        return list(records), []
    if not dataset or max_chars < 1:
        raise ValueError("dataset and positive max_chars required")
    zone = ZoneInfo(day_timezone)
    groups: dict[tuple[str, str, str], dict[str, tuple[datetime, datetime, dict]]] = defaultdict(dict)
    output = []
    rejected = []
    for record in records:
        source = record.get("source") or {}
        platform = PLATFORMS.get(str(source.get("platform", "")).casefold())
        if not platform:
            output.append(record)
            continue
        url = record.get("source_url")
        try:
            if record.get("project_id", project) != project or record.get("dataset_id", dataset) != dataset:
                raise ValueError("scope mismatch")
            if source.get("source_type") == "author_day":
                raise ValueError("already aggregated")
            native = record.get("source_native_ids") or {}
            meta = source.get("raw_metadata") or {}
            ext = source.get("extensions") or {}
            actor = native.get("author_id") or native.get("account_id") or ext.get("author_id") or meta.get("author_id") or meta.get("account_id")
            if not actor or not url:
                raise ValueError("missing stable author ID or source URL")
            created = _time(source.get("created_at"))
            edited = _time(meta.get("edited_at") or source.get("collected_at") or source.get("created_at"))
            key = (platform, str(actor), created.astimezone(zone).date().isoformat())
            old = groups[key].get(url)
            candidate = (created, edited, record)
            if old is None or (edited, _hash(record)) > (old[1], _hash(old[2])):
                groups[key][url] = candidate
        except (ValueError, TypeError) as exc:
            rejected.append({"source_url": str(url or ""), "reason": str(exc)})

    for (platform, actor, day), members in sorted(groups.items()):
        identity = (project, dataset, platform, actor, day, day_timezone)
        group_id = "urn:laclaugpt:author-day:" + _hash(identity)
        rows = sorted(members.values(), key=lambda row: (row[0], row[2]["source_url"]))
        text = ""
        posts = []
        for created, _, record in rows:
            source = record["source"]
            meta = source.get("raw_metadata") or {}
            native = record.get("source_native_ids") or {}
            body = str((record.get("content") or {}).get("text") or "")
            kind = str(meta.get("post_type") or source.get("source_type") or "post")
            if meta.get("is_repost") or meta.get("is_retweet"):
                kind = "repost"
            # Never represent an identified pure repost as the author's own statement.
            pure_repost = kind.casefold() in {"repost", "retweet", "boost", "reblog"}
            text += f"\n--- {record['source_url']} | {created.isoformat()} | {kind} ---\n"
            start = len(text)
            if not pure_repost:
                text += body
            posts.append({
                "source_url": record["source_url"], "native_ids": native,
                "created_at": created.isoformat(), "kind": kind,
                "text": body, "language": source.get("language", ""),
                "parent_source_url": source.get("parent_source_url"),
                "metadata": meta, "extensions": source.get("extensions") or {},
                "start_offset": start, "end_offset": len(text),
                "author_text_included": not pure_repost,
            })
        if len(text) > max_chars:
            rejected.append({"source_url": group_id, "reason": "oversize author-day; requires chunking"})
            continue
        revision = _hash({"text": text, "posts": posts})
        output.append({
            "source_url": group_id,
            "source_native_ids": {"author_id": actor},
            "source": {
                "platform": platform, "source_type": "author_day",
                "author": rows[-1][2]["source"].get("author", ""),
                "created_at": rows[0][0].isoformat(),
                "raw_metadata": {"author_day": {
                    "project_id": project, "dataset_id": dataset, "day": day,
                    "timezone": day_timezone, "revision": revision,
                    "post_count": len(posts), "posts": posts,
                }},
            },
            "content": {"text": text, "title": f"Author-day {day}"},
        })
    return output, rejected

def main() -> int:
    """Prepare a bounded, copied canonical JSONL sample for a shadow run."""
    import argparse
    from pathlib import Path
    from time import perf_counter

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--timezone", default="UTC")
    parser.add_argument("--max-chars", type=int, default=12000)
    parser.add_argument("--max-posts", type=int, default=500)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must differ")
    if args.max_posts < 1:
        parser.error("max-posts must be positive")
    start = perf_counter()
    with args.input.open(encoding="utf-8") as stream:
        records = []
        for line in stream:
            if line.strip():
                records.append(json.loads(line))
                if len(records) > args.max_posts:
                    parser.error("sample exceeds max-posts; export a complete bounded sample first")
    result, rejected = aggregate(
        records, project="ai26", dataset=args.dataset,
        day_timezone=args.timezone, max_chars=args.max_chars,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        for row in result:
            stream.write(_json(row) + "\n")
    print(_json({
        "input_records": len(records), "output_records": len(result),
        "rejected": rejected, "preparation_seconds": perf_counter() - start,
        "analysis_executed": False,
    }))
    return int(bool(rejected))


if __name__ == "__main__":
    raise SystemExit(main())
