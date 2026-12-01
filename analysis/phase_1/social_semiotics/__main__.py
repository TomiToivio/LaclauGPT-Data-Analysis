"""Run one source JSON through the existing five-step pipeline."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

from .inference import analyze_endpoint
from .models import SourceItem
from .pipeline import run_phase_1
from .step_2_multimodal_analysis import PROMPT as IMAGE_PROMPT
from .step_3_video_analysis import PROMPT as VIDEO_PROMPT
from .store import Phase1Store


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--db", type=Path, default=Path("data/phase1/results.sqlite"))
    parser.add_argument("--model", required=True)
    parser.add_argument("--video-model")
    parser.add_argument("--whisper-model")
    args = parser.parse_args()
    item = SourceItem.model_validate_json(args.source.read_text(encoding="utf-8"))

    def analyze(prompt: str, media: str) -> str:
        video = prompt == VIDEO_PROMPT
        if video and not args.video_model:
            raise ValueError("Configure --video-model for video inputs")
        prefix = "PHASE1_VIDEO" if video else "PHASE1"
        return analyze_endpoint(
            prompt,
            media,
            base_url=os.environ[f"{prefix}_BASE_URL"],
            api_key=os.environ.get(f"{prefix}_API_KEY", ""),
            model=args.video_model if video else args.model,
            media_kind="video" if video else "image" if prompt == IMAGE_PROMPT else None,
        )

    def keyframe(path: str) -> str:
        media_dir = args.db.parent / "media"
        media_dir.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256(path.encode()).hexdigest()
        frame = media_dir / f"{name}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-i", path, "-frames:v", "1", str(frame)],
            check=True,
            capture_output=True,
        )
        return str(frame)

    def transcript(path: str) -> str:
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
                path,
            ],
            check=True,
            capture_output=True,
        )
        if not json.loads(probe.stdout)["streams"]:
            return ""
        if not args.whisper_model:
            raise ValueError("Video has audio; configure --whisper-model")
        import whisper

        model = whisper.load_model(args.whisper_model, download_root="data/phase1/whisper")
        return model.transcribe(path)["text"]

    result = run_phase_1(
        item,
        Phase1Store(args.db),
        analyze=analyze,
        extract_keyframe=keyframe,
        extract_transcript=transcript,
    )
    print(result.model_dump_json(indent=2))
    return int(bool(result.failed))


if __name__ == "__main__":
    raise SystemExit(main())
