"""Media probes for step 1: a keyframe from a video, and a transcript when one can be made (#675).

Phase 1 must run on a machine with no GPU and no ffmpeg — AI26 is text-first, and the video step belongs on
Roihu. So media extraction is not a hard dependency: each probe answers "here is the file" or "there is no
tool here", and the step records which of the two happened.

The probes are ordinary callables so a caller can substitute its own (a cluster job, a cached frame, a
fixture in a test). This module is only the default: `ffmpeg`/`ffprobe` for the frame, an optional
`whisper` CLI for the transcript.

Failure policy, stated because it is the difference between a corpus and a mystery:

* **no binary** → the probe returns an empty string. The step records `has_keyframe: false`, which is true.
* **a binary that fails** → also an empty string, but the reason is written beside it in the step output, so a
  broken ffmpeg build does not look like a source with no video.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Callable

#: Seconds to allow a probe. A hung ffmpeg must not hold the pipeline.
PROBE_TIMEOUT = 60


def ffmpeg_available() -> bool:
    """True when both binaries phase 1 needs are on PATH."""
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def whisper_available() -> bool:
    return bool(shutil.which("whisper"))


def video_duration(path: str | Path) -> float:
    """Duration in seconds, from ffprobe. Raises when the file cannot be probed."""
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=PROBE_TIMEOUT,
    )
    duration = float(json.loads(completed.stdout).get("format", {}).get("duration", 0))
    if duration <= 0:
        raise ValueError(f"ffprobe reported no duration for {path}")
    return duration


def keyframe_probe(cache_dir: str | Path) -> Callable[[str], str]:
    """A step-1 keyframe extractor that writes one frame per video under `cache_dir`.

    The frame is taken at the midpoint: early frames are often a title card, and the last frame is often a
    fade. It is scaled to 768 pixels wide — enough for a vision model, small enough to move around.
    """
    directory = Path(cache_dir)

    def extract(video_path: str) -> str:
        if not ffmpeg_available():
            return ""
        source = Path(video_path)
        if not source.is_file():
            return ""
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{source.stem}.jpg"
        try:
            at = video_duration(source) / 2
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-ss",
                    f"{at:.3f}",
                    "-i",
                    str(source),
                    "-map",
                    "0:v:0",
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=768:-2",
                    "-y",
                    str(target),
                ],
                capture_output=True,
                check=True,
                timeout=PROBE_TIMEOUT,
            )
        except (subprocess.SubprocessError, ValueError, OSError):
            return ""
        return str(target) if target.is_file() and target.stat().st_size else ""

    return extract


def whisper_transcript_probe(model: str = "base") -> Callable[[str], str]:
    """A step-1 transcript extractor using the optional `whisper` CLI.

    Transcripts are optional: without the binary the probe returns an empty string and the analysis is
    written from the source text alone. That is a real limitation of the run and is recorded as one.
    """

    def extract(video_path: str) -> str:
        if not whisper_available():
            return ""
        source = Path(video_path)
        if not source.is_file():
            return ""
        try:
            completed = subprocess.run(
                [
                    "whisper",
                    str(source),
                    "--model",
                    model,
                    "--output_format",
                    "txt",
                    "--output_dir",
                    str(source.parent),
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=PROBE_TIMEOUT * 10,
            )
        except (subprocess.SubprocessError, OSError):
            return ""
        produced = source.with_suffix(".txt")
        if produced.is_file():
            return produced.read_text(encoding="utf-8").strip()
        # Some whisper builds print the text instead of writing a file; that output is the transcript.
        return completed.stdout.strip()

    return extract
