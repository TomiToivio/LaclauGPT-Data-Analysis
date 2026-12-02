"""
Phase 2 — Laclauian discourse analysis.

Reads one phase-1 description and asks the political question: what is being
articulated, around which nodal points, in which chains of equivalence, against what
frontier, and with what left unsaid.

Grounding: Laclau and Mouffe only — Hegemony and Socialist Strategy (1985), Laclau's
On Populist Reason (2005), and the operational vocabulary in Jørgensen and Phillips
(2002, ch. 2). Page citations are in analysis/phase_2/discourse_analysis/METHODOLOGY.md.

Nothing else is used here. No Luhmann, no Lacan, no Fairclough, no systems theory:
those are phase-3 candidates and stay there.

One rule from the project, not from the books: every political item is analysed with
this vocabulary, regardless of whether it looks populist. There is no populism
detector, and the model is forbidden from building one.
"""

import json

from . import llm

PROMPT = """You are a discourse analyst working with the theory of Ernesto Laclau and
Chantal Mouffe, and with no other theory.

From the description you are given, identify:
1. demands — the claims being made, in the actors' own wording.
2. nodal points — the signifiers other signifiers are organised around.
3. chains of equivalence — which demands are linked as equivalent, and on what basis.
4. logic of difference — which demands are kept apart, and by whom.
5. frontier — who or what is placed on the other side of the division.
6. empty or floating signifiers — which words are so load-bearing that their content
   is left open, and which are still being fought over.
7. the field of discursivity — what this discourse excludes or cannot say.
8. sedimentation — which of these arrangements is presented as simply how things are.

Rules:
- Use only Laclau and Mouffe's vocabulary: articulation, element and moment, nodal
  point, floating and empty signifier, chain of equivalence and difference, internal
  frontier, antagonism, hegemony, myth, subject position, sedimentation.
- Do not use Lacanian, systems-theoretical, critical-discourse-analytic or
  psychological vocabulary.
- Quote the material for every claim. If the material does not support a chain of
  equivalence or a frontier, say so in `abstained` and leave the field empty.
- Do not decide whether this is populism, and do not classify the actors.

Return JSON with exactly these keys:
{"demands": [..], "nodal_points": [..], "equivalence_chain": [..],
 "differences": [..], "frontier": "..", "empty_signifiers": [..],
 "excluded": "..", "sedimented": [..], "abstained": [..], "evidence": [..]}"""


def analyse(phase1, ask=llm.ask):
    """Analyse one phase-1 result. Returns the discourse reading as a dict."""
    user = "Phase 1 description of the source:\n" + json.dumps(phase1, indent=2, ensure_ascii=False)
    return llm.parse_json(ask(PROMPT, user))
