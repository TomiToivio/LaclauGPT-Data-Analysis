"""Schema for a Carpentier-style discursive-material knot (#758).

The knot is an analytical representation, not a claim that every record is an
assemblage.  Components and relations must carry evidence and a source basis;
interpretive relations are marked ``model-derived`` and can be reviewed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from ...models import Model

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
Role = Literal["discursive", "material", "expressive"]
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
AssertionKind = Literal["empirical", "coded", "model-derived"]


class KnotComponent(Model):
    component_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    kind: ComponentKind
    roles: list[Role] = Field(min_length=1)
    capacities: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)
    provenance: dict[str, Any] = Field(default_factory=dict)
    assertion_kind: AssertionKind = "coded"


class KnotRelation(Model):
    relation_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    kind: RelationKind
    interpretation: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)
    provenance: dict[str, Any] = Field(default_factory=dict)
    assertion_kind: AssertionKind = "coded"
    valid_from: datetime | None = None
    valid_to: datetime | None = None


class Assemblage(Model):
    """A provisional, overlapping or nested grouping of knot components."""

    assemblage_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = ""
    component_ids: list[str] = Field(min_length=1)
    parent_ids: list[str] = Field(default_factory=list)
    overlaps_with: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)
    provenance: dict[str, Any] = Field(default_factory=dict)
    assertion_kind: AssertionKind = "model-derived"
    valid_from: datetime | None = None
    valid_to: datetime | None = None


class KnotAnalysis(Model):
    project_id: str = Field(min_length=1)
    components: list[KnotComponent] = Field(default_factory=list)
    relations: list[KnotRelation] = Field(default_factory=list)
    assemblages: list[Assemblage] = Field(default_factory=list)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_references(self) -> "KnotAnalysis":
        component_ids = {component.component_id for component in self.components}
        if len(component_ids) != len(self.components):
            raise ValueError("knot component ids must be unique")
        for relation in self.relations:
            missing = {relation.source, relation.target} - component_ids
            if missing:
                raise ValueError(f"knot relation references missing components: {sorted(missing)}")
        assemblage_ids = {assemblage.assemblage_id for assemblage in self.assemblages}
        if len(assemblage_ids) != len(self.assemblages):
            raise ValueError("assemblage ids must be unique")
        for assemblage in self.assemblages:
            missing = set(assemblage.component_ids) - component_ids
            if missing:
                raise ValueError(
                    f"assemblage {assemblage.assemblage_id} references missing components: "
                    f"{sorted(missing)}"
                )
            missing_parents = set(assemblage.parent_ids) - assemblage_ids
            if missing_parents:
                raise ValueError(
                    f"assemblage {assemblage.assemblage_id} references missing parents: "
                    f"{sorted(missing_parents)}"
                )
            missing_overlaps = set(assemblage.overlaps_with) - assemblage_ids
            if missing_overlaps:
                raise ValueError(
                    f"assemblage {assemblage.assemblage_id} references missing overlaps: "
                    f"{sorted(missing_overlaps)}"
                )
        return self
