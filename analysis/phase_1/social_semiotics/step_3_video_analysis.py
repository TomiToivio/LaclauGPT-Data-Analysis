"""Describe the actual video sequence, not independent still images."""

from .inference import analyze
from .models import Record, Step

PROMPT = (
    "Describe the video chronologically: scenes, actions, participants, transitions, "
    "visible political content and uncertainty. Do not invent audio or identities."
)


def run(record: Record, video_provider, model: str) -> Step:
    if not record.source.video:
        return Step(status="skipped")
    return Step(
        status="complete", output=analyze(video_provider(record.source.video), model, PROMPT)
    )
