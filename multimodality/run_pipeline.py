"""Bounded researcher-operated Stage 1 TikTok video test (issue #745).

No downloading, production queue mutation or automatic cloud fallback.
The local approval manifest binds a Mongo source URL to an authorized file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from multimodality.storage import MongoStore, SqliteStore, export_csv

ROOT = Path(__file__).resolve().parents[1]
STEPS = (
    "step_1_preprocess",
    "step_2_video_analysis",
    "step_3_frame_analysis",
    "step_4_social_semiotics",
    "step_5_postprocess",
)
STAMP = re.compile(r"\b(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,3}))?\b")


def identity(project: str, url: str) -> str:
    return hashlib.sha256(f"{project}\n{url}".encode()).hexdigest()


def eligible(record: dict[str, Any], project: str) -> bool:
    source = record.get("source") or {}
    platform = record.get("source_type") or source.get("platform")
    actual_project = record.get("source_project") or record.get("project_id")
    return (
        str(actual_project).lower() == project
        and str(platform).lower() == "tiktok"
        and isinstance(record.get("source_url"), str)
        and bool(record["source_url"])
    )


def timestamps(markdown: str, duration: float) -> list[float]:
    # Only use the final explicit keyframe section, not chronological segment bounds.
    sections = re.split(r"(?im)^\s*#{1,6}\s+.*key\s*frames?.*$", markdown)
    if len(sections) < 2:
        return []
    values = set()
    for hour, minute, second, fraction in STAMP.findall(sections[-1]):
        if int(minute) >= 60 or int(second) >= 60:
            continue
        value = int(hour) * 3600 + int(minute) * 60 + int(second)
        value += int(fraction.ljust(3, "0") or "0") / 1000
        if 0 <= value < duration:
            values.add(value)
    return sorted(values)


def probe_video(path: Path) -> float:
    if not path.is_file():
        raise ValueError("approved video file unavailable")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        check=True,
        timeout=30,
    )
    data = json.loads(result.stdout)
    if not any(
        s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        for s in data["streams"]
    ):
        raise ValueError("no video stream")
    duration = float(data["format"]["duration"])
    if not 0 < duration < float("inf"):
        raise ValueError("invalid video duration")
    return duration


def run_step(
    number: int, arguments: list[str], output: Path, folder: Path, level: str, timeout: int
) -> None:
    started = time.monotonic()
    output.unlink(missing_ok=True)
    print(f"step={number} start", flush=True)
    # Child output can contain source text or provider diagnostics. Keep it private.
    with (folder / f"step_{number}.console.log").open("w", encoding="utf-8") as log:
        env = os.environ.copy()
        env["LACLAUGPT_SOCIAL_SEMIOTICS_OUT"] = str(folder)
        subprocess.run(
            [
                sys.executable,
                "-u",
                str(ROOT / "multimodality" / (STEPS[number - 1] + ".py")),
                *arguments,
                "--output",
                str(output),
                "--log-level",
                level,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            cwd=ROOT,
            timeout=timeout,
            check=True,
        )
    if not output.is_file() or not output.stat().st_size:
        raise RuntimeError(f"step {number} did not produce output")
    print(f"step={number} ok seconds={time.monotonic() - started:.1f}", flush=True)


def process(record: dict[str, Any], video: Path, folder: Path, args: argparse.Namespace) -> dict:
    duration = probe_video(video)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    text = record.get("source_text") or (record.get("content") or {}).get("text") or ""
    if not isinstance(text, str):
        raise ValueError("source text must be a string")
    metadata = folder / "metadata.json"
    metadata.write_text(
        json.dumps(
            {
                "source_project": args.project,
                "source_type": "tiktok",
                "source_url": record["source_url"],
            }
        ),
        encoding="utf-8",
    )
    outputs = [folder / f"step_{n}.md" for n in range(1, 5)] + [folder / "step_5.json"]
    common = ["--metadata", str(metadata), "--text", text]

    def step(n: int, flags: list[str]) -> None:
        run_step(n, flags, outputs[n - 1], folder, args.log_level, args.timeout)

    step(1, ["--input", str(video), *common])
    if "_transcription error:" in outputs[0].read_text(encoding="utf-8"):
        raise RuntimeError("step 1 transcription failed; inspect private log")
    step(2, ["--video", str(video), "--transcript", str(outputs[0]), *common, "--no-save"])
    stamps = timestamps(outputs[1].read_text(encoding="utf-8"), duration)
    if not stamps or len(stamps) > 30:
        raise RuntimeError("no bounded keyframe list; inspect step 2 output")
    frame_flags = []
    for i, stamp in enumerate(stamps):
        frame = folder / f"frame_{i:02}.jpg"
        frame.unlink(missing_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(stamp),
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-y",
                str(frame),
            ],
            capture_output=True,
            check=True,
            timeout=60,
        )
        if not frame.is_file() or not frame.stat().st_size:
            raise RuntimeError("frame extraction failed")
        frame_flags.extend(["--image", str(frame), "--timestamp", f"{stamp:.3f}s (requested seek)"])
    step(3, [*frame_flags, "--metadata", str(metadata), "--no-save"])
    step(
        4,
        [
            *common,
            "--transcript",
            str(outputs[0]),
            "--video-analysis",
            str(outputs[1]),
            "--frame-analysis",
            str(outputs[2]),
            "--no-save",
        ],
    )
    step(5, ["--analysis", str(outputs[3]), "--no-save"])
    structured = json.loads(outputs[4].read_text(encoding="utf-8"))
    if not isinstance(structured, dict) or not structured:
        raise ValueError("step 5 output is not a nonempty JSON object")
    return {
        "source_url": record["source_url"],
        "project": args.project,
        "provider": "qwen-cloud",
        "keyframe_requested_seconds": stamps,
        "step_documents": [p.read_text(encoding="utf-8") for p in outputs[:4]],
        "structured": structured,
        "status": "needs_human_review",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", choices=("ai26", "fi27"), required=True)
    parser.add_argument(
        "--collection", required=True, help="Existing authorized Mongo input collection"
    )
    parser.add_argument(
        "--approved-videos",
        type=Path,
        required=True,
        help="Private JSON object mapping source URL to approved local video file",
    )
    parser.add_argument("--source-url")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--allow-cloud", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Skip completed test results")
    parser.add_argument("--log-level", choices=("INFO", "DEBUG"), default="DEBUG")
    parser.add_argument("--timeout", type=int, default=900, help="Per-step wall-clock timeout")
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 20 or not 1 <= args.timeout <= 3600:
        parser.error("limit must be 1–20 and timeout 1–3600")
    if not args.dry_run and not args.allow_cloud:
        parser.error("explicit --allow-cloud required for approved test media")
    os.umask(0o077)
    approved = json.loads(args.approved_videos.read_text(encoding="utf-8"))
    if not isinstance(approved, dict):
        parser.error("approved-videos must be a JSON object")
    urls = [args.source_url] if args.source_url else list(approved)
    if any(url not in approved for url in urls):
        parser.error("source URL missing from approval manifest")
    store = MongoStore()
    output = store.db[f"multimodality_{args.project}_test_results"]
    if args.collection == output.name:
        parser.error("input collection cannot be the test output collection")
    folder = ROOT / "data" / "multimodality" / "tests" / args.project
    failed = selected = completed = 0
    try:
        for url in urls:
            if selected >= args.limit:
                break
            record = store.db[args.collection].find_one({"source_url": url})
            if not record or not eligible(record, args.project):
                print("skipped: no matching project TikTok source", flush=True)
                continue
            key = identity(args.project, url)
            try:
                video = Path(approved[url]).expanduser().resolve()
                probe_video(video)
                selected += 1
                print(f"record={key[:12]} selected project={args.project}", flush=True)
                if args.dry_run:
                    continue
                if args.resume and output.find_one({"_id": key}):
                    print("already completed", flush=True)
                    completed += 1
                    continue
                result = process(record, video, folder / key, args)
                backup = SqliteStore(folder / "results.sqlite3")
                try:
                    backup.save("test", key, result, None)
                finally:
                    backup.close()
                export_csv("test", [result], folder / key)
                output.replace_one({"_id": key}, {"_id": key, **result}, upsert=True)
                completed += 1
            except Exception as exc:
                failed += 1
                # Do not publish exception messages that can contain credentials or source data.
                print(
                    f"record={key[:12]} failed={type(exc).__name__}; inspect private logs",
                    flush=True,
                )
    finally:
        store.close()
    print(f"selected={selected} completed={completed} failed={failed}", flush=True)
    return 0 if selected and not failed else 1


if __name__ == "__main__":
    sys.exit(main())
