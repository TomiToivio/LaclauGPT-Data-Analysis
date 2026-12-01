"""Combine the available evidence into one readable descriptive analysis."""

import json

from .inference import analyze
from .models import Record, Step

PROMPT = (
    "Write a human-readable social semiotic analysis. Describe participants, events, "
    "representations, signs, composition and meaning-making across available modalities. "
    "Describe political and ideological content actually expressed, with exact source wording "
    "where possible. Separate observed evidence, cautious inference and uncertainties. "
    "Distinguish contradictions and missing modalities. Do not perform Laclauian discourse analysis."
)


def run(record: Record, provider, model: str) -> Step:
    evidence = {
        "source_text": record.source.text,
        "transcript": record.steps["1"].output["transcript"],
        "image_description": record.steps["2"].output.get("text"),
        "video_description": record.steps["3"].output.get("text"),
    }
    return Step(
        status="complete",
        output=analyze(provider, model, PROMPT, json.dumps(evidence, ensure_ascii=False)),
    )
