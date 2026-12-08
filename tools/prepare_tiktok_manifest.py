#!/usr/bin/env python3
"""Prepare a private approval manifest for the AI26 TikTok Stage 1 smoke test (#178).

Read-only against MongoDB. It selects a bounded set of AI26 TikTok records that
already carry a video media reference, downloads those objects from the approved
Allas/S3 cache, verifies that each file really has a video stream, and writes
the ``--approved-videos`` manifest consumed by ``multimodality/run_pipeline.py``.

It never processes a video, writes to MongoDB, or changes collection state.
Fail closed: no verified video means no manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from multimodality import allas  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
_REMOTE_REFERENCE = re.compile(r"^(?:allas|s3)://|^https?://", re.IGNORECASE)


def video_ref(record: dict[str, Any]) -> str:
    """Return the first usable video reference, preferring the stored object."""
    references = (record.get("content") or {}).get("media_references") or []
    for media in references:
        if not isinstance(media, dict):
            continue
        if str(media.get("kind") or "").lower() != "video":
            continue
        for key in ("object_ref", "local_ref", "ref"):
            value = str(media.get(key) or "").strip()
            if value:
                return value
    return ""


def select(records: list[dict[str, Any]], limit: int) -> list[tuple[dict[str, Any], str]]:
    """Keep only TikTok records with a video reference, up to *limit*."""
    selected: list[tuple[dict[str, Any], str]] = []
    for record in records:
        if len(selected) >= limit:
            break
        ref = video_ref(record)
        if ref:
            selected.append((record, ref))
    if not selected:
        raise ValueError("no AI26 TikTok record with a video media reference")
    return selected


def local_reference(reference: str, root: Path | None) -> Path | None:
    """Resolve a filesystem ``object_ref`` written by the localhost pilot (#653).

    The AI26 TikTok media pilot archives bytes under the collection data root while the
    Allas project quota blocks writes (#396), and stores the path relative to that root
    (``media/captured/<sha256>.mp4``). ``allas.fetch`` only understands object keys and
    URLs, so without this the verified bytes would be invisible to the selector.
    """
    if root is None or not reference or _REMOTE_REFERENCE.match(reference):
        return None
    candidate = Path(reference)
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate if candidate.is_file() else None


def probe_video(path: Path) -> float:
    """Return duration after proving the file has a real video stream."""
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError("approved video file is missing or empty")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        check=True,
        timeout=60,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams") or []
    if not any(
        stream.get("codec_type") == "video"
        and not (stream.get("disposition") or {}).get("attached_pic")
        for stream in streams
    ):
        raise ValueError("selected media has no video stream")
    duration = float((data.get("format") or {}).get("duration") or 0)
    if duration <= 0:
        raise ValueError("selected media has an invalid duration")
    return duration


def build_manifest(
    selected: list[tuple[dict[str, Any], str]],
    *,
    fetch: Callable[[str], Path | None] = allas.fetch,
    probe: Callable[[Path], float] = probe_video,
    local_media_root: Path | None = None,
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Download and verify every selected video; return manifest and report."""
    manifest: dict[str, str] = {}
    report: list[dict[str, Any]] = []
    for record, reference in selected:
        url = str(record.get("source_url") or "").strip()
        if not url:
            raise ValueError("selected record has no source_url")
        path = local_reference(reference, local_media_root)
        if path is None:
            path = fetch(reference)
        if path is None:
            raise RuntimeError("approved media could not be materialized")
        duration = probe(Path(path))
        manifest[url] = str(Path(path))
        report.append(
            {
                "source_url": url,
                "duration_seconds": round(duration, 3),
                "bytes": Path(path).stat().st_size,
                "text": str((record.get("content") or {}).get("text") or ""),
                "author": str((record.get("source") or {}).get("author") or ""),
                "created_at": str((record.get("source") or {}).get("created_at") or ""),
            }
        )
    return manifest, report


def write_private(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temporary.replace(path)
    path.chmod(0o600)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="ai26")
    parser.add_argument("--collection", default="ai26__records")
    parser.add_argument("--collection-id", default="ai26_tiktok_multimodal_test")
    parser.add_argument("--source-url")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data" / "ai26_tiktok_smoke_manifest.json",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--local-media-root",
        type=Path,
        default=None,
        help=(
            "Collection data root that relative filesystem object_ref paths resolve "
            "against — the AI26 TikTok localhost pilot (#653) archives bytes there"
        ),
    )
    parser.add_argument(
        "--bundle-dir",
        type=Path,
        default=ROOT / "data" / "ai26_tiktok_smoke",
        help="private per-record metadata bundles for the manual stepwise run",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 10:
        parser.error("limit must be 1–10")

    uri = os.getenv("LACLAUGPT_MONGODB_URI") or os.getenv("MONGODB_URI")
    database = (
        os.getenv("LACLAUGPT_MONGODB_DATABASE") or os.getenv("MONGODB_DATABASE") or "laclaugpt"
    )
    if not uri:
        parser.error("LACLAUGPT_MONGODB_URI (or MONGODB_URI) is required")

    from pymongo import MongoClient

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        query: dict[str, Any] = {"project_id": args.project, "source.platform": "tiktok"}
        if args.collection_id:
            query["collection_id"] = args.collection_id
        if args.source_url:
            query["source_url"] = args.source_url
        records = list(client[database][args.collection].find(query).limit(args.limit * 5))
    finally:
        client.close()

    try:
        selected = select(records, args.limit)
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "selected": len(selected),
                        "source_urls": [record["source_url"] for record, _ in selected],
                        "collection_id": args.collection_id,
                        "dry_run": True,
                    },
                    indent=2,
                )
            )
            return 0
        manifest, report = build_manifest(
            selected, local_media_root=args.local_media_root
        )
    except (ValueError, RuntimeError) as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    for entry in report:
        digest = hashlib.sha256(f"{args.project}\n{entry['source_url']}".encode()).hexdigest()[:12]
        bundle = args.bundle_dir / digest
        metadata = {
            "source_project": args.project,
            "source_type": "tiktok",
            "source_url": entry["source_url"],
            "text": entry["text"],
            "author": entry["author"],
            "created_at": entry["created_at"],
        }
        write_private(bundle / "metadata.json", metadata)
        entry["metadata_path"] = str(bundle / "metadata.json")

    write_private(args.output, manifest)
    report_path = args.output.with_suffix(".report.json")
    write_private(report_path, {"generated_by": "prepare_tiktok_manifest", "records": report})
    print(
        json.dumps(
            {
                "selected": len(manifest),
                "manifest": str(args.output),
                "report": str(report_path),
                "source_urls": list(manifest),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
