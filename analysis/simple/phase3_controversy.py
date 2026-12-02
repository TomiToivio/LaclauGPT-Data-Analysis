"""
Phase 3c — controversy analysis (optional).

Maps one bounded controversy: what the issues are, which actors take which position
on them, and a storyline a human can follow back to the sources.

Grounding: Venturini and Munk, Controversy Mapping: A Field Guide (2022). Details in
analysis/phase_3/extensions/CONTROVERSY_MAPPING.md.

The book's rules that matter most here: follow the actors rather than deciding for
them; weight actors by the difference they make, with evidence; state the position the
map takes; and keep the map reversible back to the material.
"""

import json

from . import llm

PROMPT = """You are mapping one bounded controversy, following Venturini and Munk
(Controversy Mapping: A Field Guide, 2022).

You are given several analysed sources from the same debate.

Do this:
1. issues — the questions the actors actually disagree about, in their own wording.
2. actors — who takes part, what they claim on each issue, and how visible they are.
   Weight each actor by the difference it makes in the material, and say what that
   weighting is based on (how often it appears, how many others respond to it).
3. positions — who lines up with whom, and the evidence for each alignment.
4. storyline — one short narrative with a beginning, middle and end, that a reader
   could follow without the rest of the report.
5. unmapped — what you left out and what that exclusion could hide.
6. position_taken — what this map does: whose visibility it raises or lowers.

Rules:
- Follow the actors: do not decide what the controversy is "really" about.
- Do not flatten it into two sides because two sides are easier to draw.
- Do not invent relations the material does not show; every claim cites a source id.
- Do not use Laclauian vocabulary here (articulation, nodal point, empty signifier,
  frontier); that reading belongs to phase 2 and is attributed there.

Return JSON with exactly these keys:
{"issues": [..],
 "actors": [{"name": "..", "claims": [..], "weight": "high|medium|low", "basis": ".."}],
 "positions": [{"actors": [..], "issue": "..", "stance": "..", "evidence": [..]}],
 "storyline": "..", "unmapped": [..], "position_taken": ".."}"""


def analyse(sources, ask=llm.ask, boundary="not stated"):
    """Map the controversy across several sources. ``boundary`` is declared, not found."""
    user = (
        "Controversy boundary (declared by the researcher): " + boundary + "\n\n"
        "Analysed sources:\n" + json.dumps(sources, indent=2, ensure_ascii=False)
    )
    result = llm.parse_json(ask(PROMPT, user))
    result["boundary"] = boundary
    return result
