"""Build the analytical graph from typed statements and relations, rejecting incomplete provenance."""

from __future__ import annotations

from ..interoperability import DiscourseStatement
from ..knowledge_graph import (
    AnalyticalGraph,
    SNARelation,
    merge_graphs,
    project_dna,
    project_sna,
)

# --------------------------------------------------------------------------------------
# Projection, publication and CLI
# --------------------------------------------------------------------------------------


def build_graph(
    statements: list[DiscourseStatement],
    relations: list[SNARelation],
    *,
    run_id: str,
    codebook_version: str,
    prompt_version: str,
) -> AnalyticalGraph:
    """Reject incomplete provenance and publish only explicit typed inputs."""
    if not all(value.strip() for value in (run_id, codebook_version, prompt_version)):
        raise ValueError("Run, codebook and prompt versions are required")
    if not statements and not relations:
        raise ValueError("No network inputs: do not publish an empty success")
    if len({s.statement_id for s in statements}) != len(statements):
        raise ValueError("Duplicate DNA statement IDs")
    if len({r.relation_id for r in relations}) != len(relations):
        raise ValueError("Duplicate SNA relation IDs")
    for s in statements:
        if s.review_status in {"REJECTED", "SUPERSEDED"}:
            raise ValueError("Rejected or superseded statement is not publishable")
        if not all(
            (
                s.actor_id.strip(),
                s.concept_id.strip(),
                s.statement_id.strip(),
                (s.qualifier or "").strip(),
                (s.evidence_id or "").strip(),
                (s.provenance_id or "").strip(),
            )
        ):
            raise ValueError("DNA requires explicit identities, stance and evidence provenance")
        if s.actor_id == s.concept_id:
            raise ValueError("Actor and concept IDs must be distinct")
    for r in relations:
        if not all(
            (
                r.relation_id.strip(),
                r.source_actor_id.strip(),
                r.target_actor_id.strip(),
                r.source_url.strip(),
                (r.provenance_id or "").strip(),
            )
        ) or not any(value.strip() for value in r.evidence_ids):
            raise ValueError("SNA requires observed identities and source evidence provenance")
        if r.relation_type == "co-occurrence":
            raise ValueError("Co-occurrence is not an observed social tie")
    # The existing projector deduplicates by raw ID; reject role collisions before it can.
    actors = {s.actor_id for s in statements} | {
        actor for r in relations for actor in (r.source_actor_id, r.target_actor_id)
    }
    concepts = {s.concept_id for s in statements}
    statement_ids = {s.statement_id for s in statements}
    sources = {f"source:{s.source_url}" for s in statements} | {
        f"source:{r.source_url}" for r in relations
    }
    roles = (actors, concepts, statement_ids, sources)
    if any(left & right for i, left in enumerate(roles) for right in roles[i + 1 :]):
        raise ValueError("Conflicting typed identities in graph inputs")
    dna = project_dna(
        sorted(statements, key=lambda s: s.statement_id), project_id="ai26", run_id=run_id
    )
    sna = project_sna(
        sorted(relations, key=lambda r: r.relation_id), project_id="ai26", run_id=run_id
    )
    review = {s.statement_id: s.review_status for s in statements}
    for edge in dna.edges:
        statement_id = edge.id.rsplit(":", 1)[0]
        edge.properties["review_status"] = review[statement_id]
    graph = merge_graphs(dna, sna)
    for element in [*graph.nodes, *graph.edges]:
        element.provenance.codebook_refs = [codebook_version]
    graph.metadata.update(
        {
            "run_id": run_id,
            "codebook_version": codebook_version,
            "prompt_version": prompt_version,
            "experimental": True,
            "dna_statements": len(statements),
            "sna_relations": len(relations),
        }
    )
    graph.validate_references()
    return graph
