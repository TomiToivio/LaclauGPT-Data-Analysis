"""Cyborg anthropology: posthumanist and cybernetic readings kept as distinct positions.

This strategy asks how a record draws the human–machine boundary, where sensing and interpretation are
distributed, and which theory the record's own vocabulary is closest to. Its disciplinary point is
negative: Foucault's dispositif, Butler's performativity, Latour's associations, Hayles's cognitive
assemblage, Bratton's stack, Haraway's cyborg, Braidotti's posthuman, Bateson's ecology of mind,
Wiener's cybernetics, Luhmann's systems and Esposito's temporal structures are **different claims about
different things**. Flattening them into one "posthumanism" would produce a reading that no author would
recognise, so each reading names the lens it uses and the evidence it has.

The second discipline is epistemic: the strategy separates what the corpus can establish (an actor
says a system is autonomous; a device is described as deciding) from what it cannot (that the device is
conscious, that a system has an interior). The Luhmann memo beside this file sets out what would count
as evidence for a systems reading at all.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402

Lens = Literal[
    "foucault_dispositif",
    "butler_performativity",
    "latour_associations",
    "hayles_cognitive_assemblage",
    "bratton_stack",
    "haraway_cyborg",
    "braidotti_posthuman",
    "bateson_ecology_of_mind",
    "wiener_cybernetics",
    "luhmann_systems",
    "esposito_temporal",
    "other",
]


class LensReading(StrategyOutput):
    """One reading under one named lens, with the span that supports it."""

    lens: Lens
    reading: str = Field(min_length=1)
    #: Whether the record itself uses this vocabulary, or the analyst applies it.
    voice: Literal["record", "analyst"] = "analyst"
    evidence_ids: list[str] = Field(default_factory=list)


class BoundaryClaim(StrategyOutput):
    """Where the record draws the human–machine boundary, and across whom."""

    boundary: str = Field(min_length=1)
    human_side: str = ""
    machine_side: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class AgencyAttribution(StrategyOutput):
    """A capacity attributed to something, and the epistemic status of that attribution."""

    agent: str = Field(min_length=1)
    capacity: str = Field(min_length=1)
    #: ``established_evidence`` = the record documents the capacity; ``attributed_by_actor`` = someone
    #: in the record claims it; ``analyst_inference`` = a reading that the evidence does not settle.
    epistemic_status: Literal[
        "established_evidence", "attributed_by_actor", "analyst_inference"
    ] = "analyst_inference"
    evidence_ids: list[str] = Field(default_factory=list)


class CyborgAnthropologyOutput(StrategyOutput):
    """Readings, boundaries and attributions for one record."""

    readings: list[LensReading] = Field(default_factory=list)
    boundaries: list[BoundaryClaim] = Field(default_factory=list)
    attributions: list[AgencyAttribution] = Field(default_factory=list)
    #: Evidence that would be needed for a systems reading, when the record gestures at one.
    systems_evidence_needed: list[str] = Field(default_factory=list)
    summary: str = ""


PROMPT = """You are a research instrument in posthumanist and cybernetic anthropology. Read one record and
describe how it draws the human–machine boundary and whose capacities it attributes to what.

Use the lenses as distinct positions. Do not merge them:
- foucault_dispositif: arrangement of discourses, institutions and techniques that positions subjects.
- butler_performativity: identities produced by repeated citation of norms.
- latour_associations: chains of associations between human and non-human actants; agency is
  distributed, not located.
- hayles_cognitive_assemblage: cognition distributed across humans and technical systems.
- bratton_stack: layered computational structure (earth, cloud, city, address, interface, user).
- haraway_cyborg: the hybrid figure that refuses the boundary, with its political stakes.
- braidotti_posthuman: the post-anthropocentric subject and its ethics.
- bateson_ecology_of_mind: mind as a system including environment and feedback.
- wiener_cybernetics: control and communication in animal and machine.
- luhmann_systems: communication as operationally closed systems (see the memo; most records will not
  support this and saying so is the correct answer).
- esposito_temporal: temporal structures and the semantics of time.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every reading, boundary and attribution.
2. Say whether a reading is the record's own vocabulary (`voice: record`) or yours (`analyst`
   `voice`). Your theory is not the source's theory.
3. Distinguish an established capability from a capacity someone attributes to a system. Never state or
   imply that a device, model or platform has experience, interiority or intention.
4. If a systems reading is gestured at but unsupported, list what evidence would be needed in
   `systems_evidence_needed` instead of asserting the reading.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="cyborg_anthropology",
    version="0.1.0",
    title="Cyborg anthropology: posthumanist and cybernetic readings, kept distinct",
    prompt=PROMPT,
    output_model=CyborgAnthropologyOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
