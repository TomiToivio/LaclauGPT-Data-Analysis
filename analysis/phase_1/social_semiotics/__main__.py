"""Run one source from JSON; repeat the command to resume."""

import argparse
import os
from pathlib import Path

from .database import Database
from .inference import Endpoint
from .models import Source
from .runner import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--db", type=Path, default=Path("data/phase1/results.sqlite"))
    parser.add_argument("--model", required=True)
    parser.add_argument("--video-model")
    parser.add_argument("--whisper-model", help="Optional local Whisper model for audio")
    args = parser.parse_args()
    provider = Endpoint(os.environ["PHASE1_BASE_URL"], os.environ.get("PHASE1_API_KEY", ""))

    def video_provider(path):
        return Endpoint(
            os.environ["PHASE1_VIDEO_BASE_URL"], os.environ.get("PHASE1_VIDEO_API_KEY", ""), path
        )

    def transcribe(path):
        import whisper

        model = whisper.load_model(args.whisper_model, download_root="data/phase1/whisper")
        return model.transcribe(path)["text"]

    source = Source.model_validate_json(args.source.read_text(encoding="utf-8"))
    db = Database(args.db)
    try:
        record = run(
            source,
            db,
            args.db.parent / "media",
            provider,
            args.model,
            video_provider,
            args.video_model or "",
            transcribe if args.whisper_model else None,
        )
        print(record.model_dump_json(indent=2))
        return int(any(step.status == "error" for step in record.steps.values()))
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
