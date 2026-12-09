"""Discourse Graphs exchange schema for the pilot (#259).

Discourse Graphs models scholarly knowledge as questions, claims and evidence and their relations. This module
is the *exchange* shape only: it projects our records into that vocabulary and never claims that the two
ontologies are the same.

Three layers are kept apart, because collapsing them is the failure this pilot is most likely to commit:

* ``empirical``  — actors, source documents, utterances, evidence spans, signifiers;
* ``interpretation`` — provisional Laclauian roles, chains, frontiers, model output;
* ``synthesis``  — researcher questions, claims about the corpus, literature evidence, counterevidence.

A politician's assertion is not a research finding, and a citation is not an equivalence. The node kinds and
the relation kinds below make that distinction structural rather than a matter of reviewer diligence.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from ...models import Model

Layer = Literal["empirical", "interpretation", "synthesis"]

#: Node kinds, each pinned to the layer it may occupy. A ``ResearchClaim`` in the empirical layer is a
#: contradiction, not a style choice.
NODE_KIND_LAYER: dict[str, Layer] = {
    "ResearchQuestion": "synthesis",
    "ResearchClaim": "synthesis",
    "ScholarlyEvidence": "synthesis",
    "AttributedUtterance": "empirical",
    "EvidenceSpan": "empirical",
    "Actor": "empirical",
    "Signifier": "empirical",
    "CandidateInterpretation": "interpretation",
    "RoleAssignment": "interpretation",
    "Frontier": "interpretation",
}


class DiscourseGraphNode(Model):
    """One node in the exchange format."""

    id: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    layer: Layer
    label: str = ""
    text: str = ""

    # Provenance is not optional. A node without a source cannot be checked, and a node without a project
    # scope can leak across studies.
    project_id: str = Field(min_length=1)
    source_id: str = ""
    evidence_ids: tuple[str, ...] = ()
    run_id: str = ""
    review_state: Literal["unreviewed", "candidate", "human_reviewed", "rejected"] = "unreviewed"

    alternatives: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _layer_matches_kind(self) -> "DiscourseGraphNode":
        expected = NODE_KIND_LAYER.get(self.kind)
        if expected is None:
            raise ValueError(f"unknown Discourse Graphs node kind: {self.kind!r}")
        if expected != self.layer:
            raise ValueError(
                f"{self.kind} belongs to the {expected} layer, not {self.layer}: "
                "keeping layers apart is the point of the pilot"
            )
        return self


class DiscourseGraphEdge(Model):
    """One relation in the exchange format.

    ``relation`` is deliberately narrow. ``supports`` and ``opposes`` are *evidential* relations — this
    evidence bears on that claim. They are not, and may not be produced from, Laclauian equivalence or
    antagonism, which are constitutive political relations between identities. The builder refuses that
    mapping rather than relying on a reviewer to notice.
    """

    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    relation: Literal[
        "supports",
        "opposes",
        "addresses",  # claim addresses a research question
        "concerns",  # claim concerns an actor / signifier
        "interpreted_as",  # empirical node → candidate interpretation
        "alternative_to",  # competing reading of the same material
    ]
    layer: Layer
    project_id: str = Field(min_length=1)
    evidence_ids: tuple[str, ...] = ()
    rationale: str = ""
    review_state: Literal["unreviewed", "candidate", "human_reviewed", "rejected"] = "unreviewed"


class DiscourseGraph(Model):
    """A projection of one analysis run into the exchange vocabulary."""

    schema_version: Literal["discourse-graphs/1"] = "discourse-graphs/1"
    project_id: str = Field(min_length=1)
    run_id: str = ""
    nodes: tuple[DiscourseGraphNode, ...] = ()
    edges: tuple[DiscourseGraphEdge, ...] = ()
    unmapped: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
