"""Sequential, single-worker execution, saving each completed or failed step."""

from pathlib import Path

from . import (
    step_1_preprocess,
    step_2_multimodal_analysis,
    step_3_video_analysis,
    step_4_social_semiotics,
    step_5_postprocess,
)
from .database import Database
from .models import Record, Source, Step


def run(
    source: Source,
    database: Database,
    media_dir: Path,
    provider,
    model: str,
    video_provider,
    video_model: str,
    transcribe=None,
) -> Record:
    record = database.load(source)
    steps = [
        lambda: step_1_preprocess.run(record, media_dir, transcribe),
        lambda: step_2_multimodal_analysis.run(record, provider, model),
        lambda: step_3_video_analysis.run(record, video_provider, video_model),
        lambda: step_4_social_semiotics.run(record, provider, model),
        lambda: step_5_postprocess.run(record, provider, model),
    ]
    for number, step in enumerate(steps, start=1):
        key = str(number)
        if key in record.steps and record.steps[key].status in ("complete", "skipped"):
            continue
        try:
            record.steps[key] = step()
        except Exception as exc:
            # Do not persist provider payloads, headers or credentials in error logs.
            record.steps[key] = Step(status="error", error=type(exc).__name__)
            database.save(record)
            return record
        database.save(record)
    return record
