"""Validate machine-readable descriptive results while preserving the original prose."""

import json

from .inference import analyze
from .models import Record, SocialSemiotics, Step

PROMPT = (
    "Convert the supplied analysis into JSON only, without adding facts. "
    "Use empty lists where evidence is absent. Schema: "
    + json.dumps(SocialSemiotics.model_json_schema())
)


def run(record: Record, provider, model: str) -> Step:
    output = analyze(provider, model, PROMPT, record.steps["4"].output["text"])
    payload = SocialSemiotics.model_validate_json(output["text"])
    output["structured"] = payload.model_dump(mode="json")
    return Step(status="complete", output=output)
