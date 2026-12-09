"""Assemblage theory: evidence-linked heterogeneous actors, arrangements, articulations and capacities.

This strategy reads a finished core analysis for the components of a *discursive-material knot* and
the relations among them: who and what is assembled, which articulations hold the arrangement
together, and what the arrangement is said to enable or constrain. It is the LLM-assisted counterpart
of the deterministic Stage 3 knot builder (`laclaugpt_data_analysis.stage3`): the builder derives
components mechanically from explicit core fields and refuses to guess membership; this strategy asks a
model to read the same text and propose relations, and it therefore has to be *stricter* about
evidence, not looser.

The theory is Carpentier's knot, read through the Spinoza → Deleuze and Guattari → Hardt and Negri →
DeLanda line. The method notes that define the vocabulary live beside this file; the codebook indexes
the relation types the shared graph contract already uses.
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

ComponentKind = Literal[
    "human",
    "collective",
    "institution",
    "device",
    "document",
    "infrastructure",
    "signifier",
    "practice",
    "event",
    "other",
]
RelationKind = Literal[
    "articulates",
    "materializes",
    "expresses",
    "invites",
    "invests",
    "enables",
    "constrains",
    "territorializes",
    "deterritorializes",
    "assembles",
    "opposes",
]


class KnotComponent(StrategyOutput):
    """One element of the arrangement, with the role the text gives it."""

    key: str = Field(min_length=1)
    kind: ComponentKind
    role: Literal["discursive", "material", "expressive"] = "discursive"
    label: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class KnotRelation(StrategyOutput):
    """One relation between components, with its interpretation and status kept apart."""

    source: str = Field(min_length=1)
    relation: RelationKind
    target: str = Field(min_length=1)
    interpretation: str = ""
    #: ``empirical`` = stated in the text; ``model_derived`` = an interpretation of it. Never mixed.
    status: Literal["empirical", "coded", "model_derived"] = "model_derived"
    evidence_ids: list[str] = Field(default_factory=list)


class AssemblageOutput(StrategyOutput):
    """Components, relations and capacities for one record."""

    components: list[KnotComponent] = Field(default_factory=list)
    relations: list[KnotRelation] = Field(default_factory=list)
    #: What the arrangement is said to enable or to constrain. Prose, each claim evidence-linked
    #: through the relation or component it summarizes.
    capacities: list[str] = Field(default_factory=list)
    summary: str = ""


PROMPT = """You are a research instrument for a discursive-material analysis of AI discourse in Finland.
Read one record and describe the arrangement it stages: components, relations, and capacities.

Definitions you must respect:
- A *component* is something the text names or points at as an element of the arrangement: a person, a
  collective, an institution, a device, a document, an infrastructure, a signifier, a practice, an
  event. Do not create a component from a topic, a theme or a co-occurrence that the text does not
  treat as an element.
- A *relation* is what the text says connects two components. Use only the relation vocabulary given
  in the output schema. Mark `status` `empirical` when the text states the connection, `coded` when it
  requires a short explicit inference from wording, and `model_derived` when it is your interpretation.
- A *capacity* is what the arrangement is said to enable, invite, constrain or foreclose.

Rules that are not negotiable:
1. Quote verbatim from the SOURCE sections for every component and relation.
2. Do not attribute intention, experience or agency to a device, document or infrastructure. You may
   record what it enables or constrains; you may not say it wants anything.
3. Do not infer a political frontier here. Articulation is not antagonism; that reading belongs to the
   core discourse analysis and is not yours to redo.
4. Do not build membership or nesting that the text does not support; leave it out and say so in
   `limitations`.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading. Cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="assemblage_theory",
    version="0.1.0",
    title="Assemblage theory: components, relations and capacities of a discursive-material knot",
    prompt=PROMPT,
    output_model=AssemblageOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
