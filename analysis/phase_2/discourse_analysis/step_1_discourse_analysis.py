"""Phase 2, step 1 — Laclauian discourse analysis (#675).

This is the step that puts the Laclau into LaclauGPT. It reads the descriptive
social-semiotic analysis produced by phase 1 and asks a text model to analyse
the same item through the discourse theory of Ernesto Laclau and Chantal Mouffe
— and through nothing else. See METHODOLOGY.md for the boundary and the reasons.

The framework is applied to every political item, not to a subset that has
already been classified as populist. That is the position agreed by Tomi Toivio
and Emilia Palonen: populist reason is the general form of the political, so
there is no populist/non-populist gate and no ideology classifier here; the
concepts are analytical lenses, not verdicts. The attribution belongs in this
docstring, not in the prompt: the prompt carries one theory, not a bibliography.

This module is intentionally not connected to the production pipeline yet. It
is a small, independently testable package on the development branch.
"""

from __future__ import annotations

from typing import Callable

from .models import Phase1Handoff, StepResult, StepStatus

Analyze = Callable[[str, str], str]

PROMPT_VERSION = "phase2-discourse-laclau-mouffe-v2"

PROMPT = """You are a political discourse analyst applying the discourse theory of Ernesto Laclau and
Chantal Mouffe, and only that theory.

Analyse the supplied source using the following questions, applying them to all political material
regardless of whether the actor, party, ideology or text is conventionally called populist:

- What demands, claims, values and identities are articulated?
- Which signifiers become nodal points, and which remain floating or empty? Explain the evidence for the
  distinction rather than assuming that every repeated word is a nodal point.
- What chains of equivalence and difference connect the demands and identities? Quote or closely
  paraphrase the source evidence.
- Is a political frontier or antagonism constructed? Who is included in the collective subject, who is
  excluded, and what evidence supports that boundary?
- What subject positions, leadership claims and hegemonic projects are visible?
- Where are the absences, ambiguities and alternative readings? Do not invent a people/elite opposition,
  an antagonism or a populist structure merely because the theory makes it relevant.

Use the following vocabulary, and only this vocabulary: articulation, discourse, element and moment,
field of discursivity, closure, nodal point, floating signifier, empty signifier, chain of equivalence,
logic of difference, internal frontier, antagonism, hegemony, myth, subject position, sedimentation and
reactivation, democratic and popular demand.

Do not use Lacanian, Zizekian, systems-theoretical, critical-discourse-analytic or psychological
concepts. Those belong to phase 3 as separately attributed layers; importing them here would mix theories
inside one record that cannot say which theory produced which claim.

Use the phase-1 social-semiotic description as evidence, not as a conclusion to repeat. Use the source
text when it is supplied. Do not use external ideology taxonomies, sentiment scores, DNA, SNA, RDF or
knowledge-graph categories. Do not turn the analysis into a populism score or a binary classification.

Write in English as a structured academic analysis with clear headings and short paragraphs. Preserve
consequential original-language wording and mark translations. Attribute claims to the item; do not
endorse them. Separate observation, evidence-based interpretation and limitations.
"""


def _evidence(item: Phase1Handoff) -> str:
    """Assemble only what phase 1 actually produced, labelled by source."""
    parts = [
        "PHASE 1 SOCIAL-SEMIOTIC ANALYSIS:",
        item.social_semiotics.strip(),
    ]
    if item.text.strip():
        parts += ["", "SOURCE TEXT:", item.text.strip()]
    if item.modes_available:
        parts += ["", "MODES AVAILABLE IN PHASE 1: " + ", ".join(item.modes_available)]
    return "\n".join(parts)


def run(item: Phase1Handoff, *, analyze: Analyze) -> StepResult:
    """Run the one phase-2 analysis step for a phase-1 result."""
    if not item.social_semiotics.strip():
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.SKIPPED,
            reason="no_phase1_analysis",
        )

    analysis = analyze(PROMPT, _evidence(item)).strip()
    if not analysis:
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.FAILED,
            error="the model returned an empty discourse analysis",
        )
    if len(analysis) < 120:
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.FAILED,
            error=f"analysis is {len(analysis)} characters; at least 120 are required",
        )
    return StepResult(
        step="discourse_analysis",
        status=StepStatus.DONE,
        output={
            "analysis": analysis,
            "prompt_version": PROMPT_VERSION,
            "evidence_modes": list(item.modes_available),
        },
    )
