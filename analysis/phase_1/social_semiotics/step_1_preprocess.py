"""Extract a single keyframe and transcribe audio when available."""

import hashlib
import json
import subprocess
from pathlib import Path

from .models import Record, Step


def run(record: Record, media_dir: Path, transcribe=None) -> Step:
    source = record.source
    for filename in (source.image, source.video):
        if filename and not Path(filename).is_file():
            raise FileNotFoundError(filename)
    output = {"text": source.text, "transcript": source.transcript, "image": source.image}
    if source.video:
        media_dir.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha256(source.source_url.encode()).hexdigest()
        frame = media_dir / f"{key}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-i", source.video, "-frames:v", "1", str(frame)],
            check=True,
            capture_output=True,
        )
        output["image"] = str(frame)
        if not source.transcript:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a",
                    "-show_streams",
                    "-of",
                    "json",
                    source.video,
                ],
                check=True,
                capture_output=True,
            )
            if json.loads(probe.stdout)["streams"]:
                if transcribe is None:
                    raise ValueError(
                        "Video has audio; configure transcription or supply transcript"
                    )
                output["transcript"] = transcribe(source.video)
    return Step(status="complete", output=output)
