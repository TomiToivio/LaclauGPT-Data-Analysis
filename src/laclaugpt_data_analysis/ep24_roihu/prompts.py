"""Phase 1 pre-analysis and Laclau/Mouffe discourse prompts (#1049).

`PREANALYSIS_SYSTEM` and `DISCOURSE_SYSTEM` are the system prompts, `ANALYSIS_KEYS` the
list-valued keys the discourse payload is normalised to, and `parse_object` parses the
model response (accepting one fenced code block) as a JSON object.
"""

from __future__ import annotations

import json
from typing import Any

PREANALYSIS_SYSTEM = """Perform Phase 1 multimodal social-semiotic pre-analysis only.
Be descriptive, evidence-anchored, modality-preserving, and uncertainty-preserving.
Do not classify ideology, party alignment, populism, sentiment, hegemony, antagonistic
frontiers, political demands/subjects, nodal points, empty/floating signifiers, or
equivalence/difference chains. Return one JSON object matching the supplied schema shape.
Keep exact source-language text when directly evidenced. Every substantive observation
must cite evidence_ids tied to source text, OCR, ASR, or a frame/timestamp."""


DISCOURSE_SYSTEM = """Perform cautious evidence-first Laclau/Mouffe/Palonen analysis using
the validated Phase 1 descriptive pre-analysis plus researcher-grounded normalization
context. Return one JSON object with list-valued keys: entities, themes, signifiers,
demands, collective_subjects, frontiers, affects, chains_equivalence, chains_difference,
nodal_point_candidates, floating_signifier_candidates, empty_signifier_candidates,
evidence, uncertainty_notes. Researcher codebook matches are context, not proof.
Co-occurrence is not articulation; criticism is not automatically antagonism; abstain
when evidence is weak."""


ANALYSIS_KEYS = (
    "entities",
    "themes",
    "signifiers",
    "demands",
    "collective_subjects",
    "frontiers",
    "affects",
    "chains_equivalence",
    "chains_difference",
    "nodal_point_candidates",
    "floating_signifier_candidates",
    "empty_signifier_candidates",
    "evidence",
    "uncertainty_notes",
)


def parse_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    fence = "```"
    if text.startswith(fence):
        lines = text.splitlines()[1:]
        if lines and lines[-1].strip() == fence:
            lines = lines[:-1]
        text = "\n".join(lines)
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("model response must be JSON object")
    return payload
