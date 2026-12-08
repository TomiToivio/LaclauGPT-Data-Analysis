"""Read-only selection of a bounded AI26/FI27 TikTok video sample for a Stage 1 smoke test.

The five step scripts are TOMI-LOCKED; this module does not touch them. It answers one question
before any cloud call happens: *which canonical TikTok records have a video attachment whose bytes
are actually on this host*, so a researcher can preview the sample, approve it, and only then hand
it to `run_pipeline.py`.

Two properties matter more than convenience:

* **Fail closed.** An empty selection, an explicit source that is not eligible, or an ambiguous
  platform is an error (exit 2/3), never a silent fallback to "whatever else was in the collection".
* **Say why not.** Every candidate that is rejected is counted under a named reason, because
  "0 records" and "332 records whose signed URLs expired" are different research facts.

The output manifest is the exact file `run_pipeline.py --approved-videos` consumes:
``{source_url: absolute local video path}``.

Usage (see the umbrella runbook `docs/AI26_TIKTOK_MULTIMODAL_SMOKE_TEST.md`)::

    python multimodality/select_video_sample.py --project ai26 --limit 3 --dry-run
    python multimodality/select_video_sample.py --project ai26 --limit 3 \
        --output data/approved-ai26.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Iterator

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    # Run as a script (``python multimodality/select_video_sample.py``): make the repository
    # root importable so ``multimodality.storage`` resolves, exactly like run_pipeline.py.
    sys.path.insert(0, str(ROOT))
VIDEO_WORDS = ("video", "mp4", "mov", "webm")


def project_of(record: dict[str, Any]) -> str:
    """The study a record belongs to, from whichever canonical field carries it."""
    handoff = record.get("handoff") or {}
    value = (
        record.get("project_id") or handoff.get("project_id") or record.get("source_project") or ""
    )
    return str(value).strip().lower()


def platform_of(record: dict[str, Any]) -> str:
    source = record.get("source") or {}
    value = record.get("source_type") or source.get("platform") or ""
    return str(value).strip().lower()


def video_references(record: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Media references that claim to be a video (thumbnails and stills are not videos)."""
    content = record.get("content") or {}
    for ref in content.get("media_references") or []:
        if not isinstance(ref, dict):
            continue
        kind = str(ref.get("kind") or "").strip().lower()
        media_type = str(ref.get("media_type") or "").strip().lower()
        if kind in {"thumbnail", "image", "still", "cover", "audio"}:
            continue
        if "video" in kind or any(word in media_type for word in VIDEO_WORDS):
            yield ref


def archived_path(ref: dict[str, Any], media_root: Path | None = None) -> Path | None:
    """The local file a media reference points at, if the record carries a stored copy.

    ``local_ref`` is the downloader's local copy; ``object_ref`` is the durable store key, which
    is also a filesystem path when the deployment uses the filesystem object backend. A reference
    holding only a signed ``url`` is *not* archived: that URL expires.
    """
    for key in ("local_ref", "object_ref"):
        raw = str(ref.get(key) or "").strip()
        if not raw:
            continue
        path = Path(os.path.expanduser(raw))
        if not path.is_absolute() and media_root is not None:
            path = media_root / path
        return path
    return None


def probe_video(path: Path) -> str | None:
    """``None`` when the file decodes as a video with a real video stream, else the reason."""
    if not path.is_file():
        return "media_missing"
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return "media_unreadable"
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return "media_unreadable"
    streams = data.get("streams") or []
    if not any(
        stream.get("codec_type") == "video"
        and not (stream.get("disposition") or {}).get("attached_pic")
        for stream in streams
    ):
        return "media_unreadable"
    raw_duration = (data.get("format") or {}).get("duration")
    try:
        duration = float(str(raw_duration))
    except (TypeError, ValueError):
        return "media_unreadable"
    return None if 0 < duration else "media_unreadable"


def candidate(record: dict[str, Any], media_root: Path | None = None) -> dict[str, Any]:
    """Classify one record: ``{"status": "eligible"|"<reason>", ...}``."""
    source_url = str(record.get("source_url") or "").strip()
    content = record.get("content") or {}
    base = {
        "source_url": source_url,
        "author": str((record.get("source") or {}).get("author") or ""),
        "created_at": str((record.get("source") or {}).get("created_at") or ""),
        "text": str(content.get("text") or "")[:160],
    }
    refs = list(video_references(record))
    if not refs:
        return {**base, "status": "no_video_attachment"}
    paths = [p for p in (archived_path(ref, media_root) for ref in refs) if p is not None]
    if not paths:
        return {**base, "status": "media_not_archived"}
    usable = None
    for path in paths:
        reason = probe_video(path)
        if reason is None:
            usable = path
            break
    if usable is None:
        return {**base, "status": probe_video(paths[0]) or "media_unreadable"}
    return {
        **base,
        "status": "eligible",
        "media_path": str(usable.resolve()),
        "media_kind": str(refs[0].get("kind") or refs[0].get("media_type") or "video"),
    }


def select(
    records: Iterable[dict[str, Any]],
    *,
    project: str,
    limit: int,
    source_urls: Iterable[str] | None = None,
    media_root: Path | None = None,
) -> dict[str, Any]:
    """Build the bounded sample and the exclusion census. Pure but for ``ffprobe`` reads."""
    project = project.strip().lower()
    wanted = {url.strip() for url in (source_urls or []) if url.strip()}
    counts: Counter[str] = Counter()
    eligible: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for record in records:
        verdict = candidate(record, media_root)
        url = verdict["source_url"]
        if project_of(record) != project:
            counts["wrong_project"] += 1
            continue
        if platform_of(record) != "tiktok":
            counts["wrong_platform"] += 1
            continue
        if not url:
            counts["no_source_url"] += 1
            continue
        if wanted and url not in wanted:
            counts["not_requested"] += 1
            continue
        if url in seen_urls:
            counts["duplicate"] += 1
            continue
        seen_urls.add(url)
        counts[verdict["status"]] += 1
        if verdict["status"] == "eligible":
            eligible.append(verdict)
    eligible.sort(key=lambda item: (item["created_at"], item["source_url"]), reverse=True)
    selected = eligible[:limit]
    missing = sorted(wanted - {item["source_url"] for item in selected})
    return {
        "project": project,
        "requested_urls": sorted(wanted),
        "limit": limit,
        "counts": dict(sorted(counts.items())),
        "candidates": len(eligible),
        "selected": selected,
        "missing_requested_urls": missing,
    }


def query(collection: str, source_urls: Iterable[str] | None) -> Iterable[dict[str, Any]]:
    """Read candidate records from the canonical collection (no writes, no projections lost)."""
    from multimodality.storage import MongoStore

    store = MongoStore()
    try:
        selector: dict[str, Any] = {"source.platform": "tiktok"}
        urls = [url for url in (source_urls or []) if url]
        if urls:
            selector = {"$or": [{"source_url": url} for url in urls]}
        yield from store.db[collection].find(
            selector,
            {
                "source_url": 1,
                "project_id": 1,
                "source_project": 1,
                "handoff": 1,
                "source_type": 1,
                "source.platform": 1,
                "source.author": 1,
                "source.created_at": 1,
                "content.text": 1,
                "content.media_references": 1,
            },
        )
    finally:
        store.close()


def render(summary: dict[str, Any]) -> str:
    lines = [
        f"project={summary['project']} limit={summary['limit']} "
        f"candidates={summary['candidates']} selected={len(summary['selected'])}"
    ]
    if summary["requested_urls"]:
        lines.append(f"requested={len(summary['requested_urls'])}")
    for reason, count in summary["counts"].items():
        lines.append(f"  {reason}={count}")
    for item in summary["selected"]:
        lines.append(
            f"  * {item['source_url']} | {item['author']} | {item['created_at']} | "
            f"{item['media_kind']} | {item['media_path']}"
        )
    if summary["missing_requested_urls"]:
        lines.append("missing or ineligible requested URLs:")
        lines.extend(f"  ! {url}" for url in summary["missing_requested_urls"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Select a bounded AI26/FI27 TikTok video sample with archived bytes.",
    )
    parser.add_argument("--project", choices=("ai26", "fi27"), required=True)
    parser.add_argument("--collection", help="Canonical collection (default: <project>__records)")
    parser.add_argument(
        "--source-url",
        action="append",
        default=[],
        help="Restrict to these canonical TikTok URLs (repeatable)",
    )
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument(
        "--media-root", type=Path, help="Prefix for relative local_ref/object_ref paths"
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the approval manifest here (mode 0600); default: print only",
    )
    parser.add_argument("--json", action="store_true", help="Print the summary as JSON")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 20:
        parser.error("limit must be 1–20: this is a smoke test, not a batch run")
    collection = args.collection or f"{args.project}__records"
    summary = select(
        query(collection, args.source_url),
        project=args.project,
        limit=args.limit,
        source_urls=args.source_url,
        media_root=args.media_root,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False) if args.json else render(summary))
    if summary["selected"] and args.output:
        manifest = {item["source_url"]: item["media_path"] for item in summary["selected"]}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.touch(mode=0o600, exist_ok=True)
        args.output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
        args.output.chmod(0o600)
        print(f"manifest: {args.output}")
    if summary["missing_requested_urls"]:
        print("an explicitly requested source is not eligible", file=sys.stderr)
        return 3
    if not summary["selected"]:
        print("selection is empty: nothing eligible to process (fail closed)", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
