"""Describe one keyframe or source image."""

from .inference import analyze
from .models import Record, Step

PROMPT = (
    "Describe visible participants, actions, text, symbols, composition, salience "
    "and interface elements. Note uncertainty. Describe political signs without assigning ideology."
)


def run(record: Record, provider, model: str) -> Step:
    image = record.steps["1"].output["image"]
    if not image:
        return Step(status="skipped")
    return Step(status="complete", output=analyze(provider, model, PROMPT, images=[image]))
