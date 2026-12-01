"""The default keyframe probe: one frame per video, from the middle (#675).

Step 1 takes its keyframe extractor as an injected callable, so the pipeline can run on a host with no
ffmpeg. This is the default the command line uses, kept as its own module so that a cluster job, a cached
frame and a test fixture are interchangeable with it.

Two choices differ from the obvious implementation, and each was made for a reason visible in the output:

* **The midpoint, not the first frame.** The first frame of a news clip is a title card, a fade or a black
  frame, and a vision model describing it learns nothing about the item. The midpoint is inside the item by
  construction.
* **An absent or broken tool returns an empty string.** Phase 1 records `has_keyframe: false` and the
  analysis is written from text, which is honest. Raising instead would make a missing binary look like a
  failure of the source, and `check=True` on a broken ffmpeg build would abort a batch that could have
  finished.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable

#: Seconds a single probe may take. A hung ffmpeg must not hold a batch.
PROBE_TIMEOUT = 60


def ffmpeg_available() -> bool:
    """True when both binaries the probe needs are on PATH."""
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def video_duration(path: str | Path) -> float:
    """Duration in seconds, from ffprobe. Raises when the file cannot be probed."""
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=PROBE_TIMEOUT,
    )
    duration = float(json.loads(completed.stdout).get("format", {}).get("duration", 0))
    if duration <= 0:
        raise ValueError(f"ffprobe reported no duration for {path}")
    return duration


def keyframe_probe(cache_dir: str | Path, *, at_fraction: float = 0.5) -> Callable[[str], str]:
    """A step-1 extractor writing one frame per video into `cache_dir`.

    The frame is scaled to 768 pixels wide: enough for a vision model, small enough to move between hosts.
    The returned callable answers with a path, or with `""` when there is no tool, no file, or the
    extraction failed — never with a path to a file that does not exist.
    """
    directory = Path(cache_dir)
    fraction = min(max(at_fraction, 0.0), 1.0)

    def extract(video_path: str) -> str:
        if not ffmpeg_available():
            return ""
        source = Path(video_path)
        if not source.is_file():
            return ""
        directory.mkdir(parents=True, exist_ok=True)
        target = None
        try:
            at = video_duration(source) * fraction
            with NamedTemporaryFile(dir=directory, suffix=".jpg", delete=False) as frame:
                target = Path(frame.name)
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
            if target.stat().st_size:
                return str(target)
        except (subprocess.SubprocessError, ValueError, OSError):
            pass
        if target is not None:
            target.unlink(missing_ok=True)
        return ""

    return extract
