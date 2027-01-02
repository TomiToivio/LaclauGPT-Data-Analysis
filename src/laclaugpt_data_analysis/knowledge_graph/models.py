"""Graph data model for the analytical knowledge graph (nodes, edges, provenance, SNA objects)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from ..models import Model

KG_SCHEMA_VERSION = "1.0.0"
AssertionKind = Literal["empirical", "coded", "model-derived", "graph-statistical"]
Layer = Literal["source", "laclau", "dna", "sna", "cross-layer"]


class GraphProvenance(Model):
    """Where a graph element came from: source, run, method, model, codebook and evidence references."""

    source_id: str
    source_url: str | None = None
    run_id: str | None = None
    provenance_id: str | None = None
    method: str | None = None
    model: str | None = None
    config_id: str | None = None
    codebook_refs: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    transformation: str | None = None


class GraphNode(Model):
    """One node of the analytical graph: a stable URI, a layer, and the provenance that justifies it."""

    id: str
    uri: str
    kind: str
    layer: Layer
    label: str | None = None
    assertion_kind: AssertionKind = "coded"
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: GraphProvenance
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    snapshot_id: str | None = None


class GraphEdge(Model):
    """One relation between two nodes, carrying its layer, whether it is directed, and its provenance."""

    id: str
    uri: str
    source: str
    target: str
    kind: str
    layer: Layer
    directed: bool = True
    weight: float | None = None
    assertion_kind: AssertionKind = "coded"
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: GraphProvenance
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    snapshot_id: str | None = None


class AnalyticalGraph(Model):
    """A project's knowledge graph - nodes, edges and metadata - whose references must resolve inside the graph."""

    schema_version: str = KG_SCHEMA_VERSION
    project_id: str
    base_uri: str
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def validate_references(self) -> None:
        node_ids = {node.id for node in self.nodes}
        missing = sorted(
            {
                ref
                for edge in self.edges
                for ref in (edge.source, edge.target)
                if ref not in node_ids
            }
        )
        if missing:
            raise ValueError(f"Graph edges reference missing nodes: {missing}")


class SNARelation(Model):
    """One social-network tie observed in the corpus: its two actors, relation type and supporting evidence."""

    relation_id: str
    source_actor_id: str
    target_actor_id: str
    relation_type: Literal[
        "reply", "mention", "repost", "share", "hyperlink", "co-occurrence", "follow", "membership"
    ]
    source_url: str
    timestamp: datetime | None = None
    directed: bool = True
    weight: float = Field(default=1.0, ge=0)
    platform: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    provenance_id: str | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class SNADerivedResult(Model):
    """A metric computed over relations - centrality, component, community, role or position - with its method and time window."""

    result_id: str
    actor_id: str | None = None
    community_id: str | None = None
    metric: Literal["centrality", "component", "community", "role", "position"]
    value: str | float | int
    source_relation_ids: list[str] = Field(default_factory=list)
    window_start: datetime | None = None
    window_end: datetime | None = None
    snapshot_id: str
    provenance_id: str | None = None
    method: str
    parameters: dict[str, Any] = Field(default_factory=dict)
