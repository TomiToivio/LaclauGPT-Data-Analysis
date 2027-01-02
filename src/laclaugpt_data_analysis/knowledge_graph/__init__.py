"""Storage-neutral analytical knowledge graph for LaclauGPT.

The canonical record remains authoritative. This package builds an optional graph
projection that preserves semantic identity across RDF, local files, MongoDB,
ArangoDB, DNA and SNA workflows without changing Phase-0 execution. The
implementation lives in the sibling modules (models, projection, stores,
rdf_projection); this package re-exports the surface the old single module
exposed so existing imports keep working.
"""

from __future__ import annotations

from .models import (
    KG_SCHEMA_VERSION,
    AnalyticalGraph,
    AssertionKind,
    GraphEdge,
    GraphNode,
    GraphProvenance,
    Layer,
    SNADerivedResult,
    SNARelation,
)
from .projection import (
    _edge_uri,
    _first_attr,
    _prov,
    _statement_evidence_ids,
    _statement_provenance_id,
    _statement_text,
    canonical_actor_uri,
    canonical_concept_uri,
    merge_graphs,
    project_dna,
    project_laclau_record,
    project_sna,
)
from .rdf_projection import (
    graph_to_rdf,
    serialize_graph_rdf,
)
from .stores import (
    ArangoGraphStore,
    CSVGraphStore,
    GraphStore,
    MongoGraphStore,
    SQLiteGraphStore,
    _edge_row,
    _json,
    _node_row,
)

__all__ = [
    "AnalyticalGraph",
    "ArangoGraphStore",
    "AssertionKind",
    "CSVGraphStore",
    "GraphEdge",
    "GraphNode",
    "GraphProvenance",
    "GraphStore",
    "KG_SCHEMA_VERSION",
    "Layer",
    "MongoGraphStore",
    "SNADerivedResult",
    "SNARelation",
    "SQLiteGraphStore",
    "_edge_row",
    "_edge_uri",
    "_first_attr",
    "_json",
    "_node_row",
    "_prov",
    "_statement_evidence_ids",
    "_statement_provenance_id",
    "_statement_text",
    "canonical_actor_uri",
    "canonical_concept_uri",
    "graph_to_rdf",
    "merge_graphs",
    "project_dna",
    "project_laclau_record",
    "project_sna",
    "serialize_graph_rdf",
]
