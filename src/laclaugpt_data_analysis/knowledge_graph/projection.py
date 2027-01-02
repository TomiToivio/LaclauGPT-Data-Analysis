"""Project canonical records, DNA statements and SNA relations into the common graph, and merge layers."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Sequence

from ..canonical import CanonicalRecord
from ..interoperability import DiscourseStatement
from ..rdf import DEFAULT_RESOURCE_BASE, stable_uri
from .models import (
    AnalyticalGraph,
    GraphEdge,
    GraphNode,
    GraphProvenance,
    SNADerivedResult,
    SNARelation,
)


def _edge_uri(base_uri: str, project_id: str, kind: str, edge_id: str) -> str:
    return stable_uri(base_uri, project_id, f"edge/{kind}", edge_id)


def canonical_actor_uri(base_uri: str, project_id: str, actor_id: str) -> str:
    """Shared actor identity for Laclau, DNA and SNA layers."""
    return stable_uri(base_uri, project_id, "actor", actor_id)


def canonical_concept_uri(base_uri: str, project_id: str, concept_id: str) -> str:
    """Stable URI for a concept in a project's graph; the same concept always yields the same URI."""
    return stable_uri(base_uri, project_id, "concept", concept_id)


def _prov(
    *,
    source_id: str,
    source_url: str | None,
    run_id: str | None,
    provenance_id: str | None,
    method: str | None,
    model: str | None = None,
    codebook_refs: Sequence[str] = (),
    evidence_ids: Sequence[str] = (),
    transformation: str | None = None,
) -> GraphProvenance:
    return GraphProvenance(
        source_id=source_id,
        source_url=source_url,
        run_id=run_id,
        provenance_id=provenance_id,
        method=method,
        model=model,
        codebook_refs=list(codebook_refs),
        evidence_ids=list(evidence_ids),
        transformation=transformation,
    )


@dataclass
class _LaclauProjection:
    """One Laclau record being projected: the record, its graph and every identifier it shares."""

    record: CanonicalRecord
    graph: AnalyticalGraph
    project_id: str
    base_uri: str
    run_key: str
    source_id: str
    provenance_by_id: dict[str, Any]


def _project_source_node(p: _LaclauProjection) -> None:
    """Add the source node: the empirical anchor every Laclau claim is about."""
    p.graph.nodes.append(
        GraphNode(
            id=p.source_id,
            uri=stable_uri(p.base_uri, p.project_id, "source", p.record.source_url),
            kind="source",
            layer="source",
            label=p.record.content.title or p.record.source_url,
            assertion_kind="empirical",
            properties={
                "platform": p.record.source.platform,
                "language": p.record.content.language or p.record.source.language,
                "region": p.record.source.region if hasattr(p.record.source, "region") else None,
                "country": p.record.source.country,
                "created_at": p.record.source.created_at.isoformat()
                if p.record.source.created_at
                else None,
            },
            provenance=_prov(
                source_id=p.source_id,
                source_url=p.record.source_url,
                run_id=p.run_key,
                provenance_id=None,
                method="collection-source",
            ),
        )
    )


def _project_object_nodes(p: _LaclauProjection) -> None:
    """Add one node per analytical object, with its provenance, review state and evidence."""
    object_groups = {
        "actor": p.record.analysis.entities,
        "theme": p.record.analysis.themes,
        "formation": p.record.analysis.formations,
        "signifier": p.record.analysis.signifiers,
        "nodal-point": p.record.analysis.nodal_points,
        "floating-signifier": p.record.analysis.floating_signifiers,
        "empty-signifier": p.record.analysis.empty_signifier_candidates,
        "imaginary": p.record.analysis.imaginaries,
        "collective-subject": p.record.analysis.collective_subjects,
        # Legacy view of the same objects, for records analysed before #452.
        "other": p.record.analysis.them,
        "frontier": p.record.analysis.frontier,
        "affect": p.record.analysis.affects,
    }
    for kind, objects in object_groups.items():
        for obj in objects:
            object_id = getattr(obj, "entity_id", None) or getattr(obj, "object_id", None)
            label = getattr(obj, "label", None)
            prov_id = getattr(obj, "provenance_id", None)
            evidence_ids = list(getattr(obj, "evidence_ids", []))
            raw_prov = p.provenance_by_id.get(prov_id)
            node_uri = (
                canonical_actor_uri(p.base_uri, p.project_id, object_id)
                if kind == "actor"
                else canonical_concept_uri(p.base_uri, p.project_id, object_id)
            )
            p.graph.nodes.append(
                GraphNode(
                    id=object_id,
                    uri=node_uri,
                    kind=kind,
                    layer="laclau",
                    label=label,
                    assertion_kind="coded",
                    properties={
                        "review_status": getattr(obj, "review_status", "PROVISIONAL"),
                        "confidence": getattr(obj, "confidence", None),
                        "uncertainty": getattr(obj, "uncertainty", None),
                    },
                    provenance=_prov(
                        source_id=p.source_id,
                        source_url=p.record.source_url,
                        run_id=p.run_key,
                        provenance_id=prov_id,
                        method=raw_prov.method if raw_prov else "laclau-discourse-analysis",
                        model=raw_prov.model if raw_prov else None,
                        codebook_refs=p.record.analysis.codebook_refs,
                        evidence_ids=evidence_ids,
                        transformation="canonical-record-to-knowledge-graph",
                    ),
                )
            )


def _project_relations(p: _LaclauProjection, known_nodes: set[str]) -> None:
    """Add relation edges; endpoints that name no known node get a reference placeholder first."""
    relations = (
        list(p.record.analysis.relations)
        + list(p.record.analysis.antagonisms)
        + list(p.record.analysis.actor_entity_relations)
    )
    for relation in relations:
        for endpoint in (relation.source_ref, relation.target_ref):
            if endpoint not in known_nodes:
                p.graph.nodes.append(
                    GraphNode(
                        id=endpoint,
                        uri=canonical_concept_uri(p.base_uri, p.project_id, endpoint),
                        kind="reference",
                        layer="laclau",
                        assertion_kind="coded",
                        provenance=_prov(
                            source_id=p.source_id,
                            source_url=p.record.source_url,
                            run_id=p.run_key,
                            provenance_id=relation.provenance_id,
                            method="laclau-reference-placeholder",
                        ),
                    )
                )
                known_nodes.add(endpoint)
        raw_prov = p.provenance_by_id.get(relation.provenance_id)
        p.graph.edges.append(
            GraphEdge(
                id=relation.relation_id,
                uri=_edge_uri(p.base_uri, p.project_id, "laclau", relation.relation_id),
                source=relation.source_ref,
                target=relation.target_ref,
                kind=relation.relation_type,
                layer="laclau",
                assertion_kind="coded",
                properties={"review_status": relation.review_status},
                provenance=_prov(
                    source_id=p.source_id,
                    source_url=p.record.source_url,
                    run_id=p.run_key,
                    provenance_id=relation.provenance_id,
                    method=raw_prov.method if raw_prov else "laclau-discourse-analysis",
                    model=raw_prov.model if raw_prov else None,
                    codebook_refs=p.record.analysis.codebook_refs,
                    evidence_ids=relation.evidence_ids,
                    transformation="canonical-relation-to-knowledge-graph",
                ),
            )
        )


def _project_chains(p: _LaclauProjection, known_nodes: set[str]) -> None:
    """Add equivalence and difference chains with their members and membership edges."""
    for chain in list(p.record.analysis.equivalence_chains) + list(
        p.record.analysis.difference_chains
    ):
        chain_node_id = f"chain:{chain.chain_id}"
        p.graph.nodes.append(
            GraphNode(
                id=chain_node_id,
                uri=stable_uri(p.base_uri, p.project_id, "chain", chain.chain_id),
                kind=f"{chain.chain_type}-chain",
                layer="laclau",
                assertion_kind="coded",
                properties={"review_status": chain.review_status},
                provenance=_prov(
                    source_id=p.source_id,
                    source_url=p.record.source_url,
                    run_id=p.run_key,
                    provenance_id=chain.provenance_id,
                    method="laclau-discourse-analysis",
                    evidence_ids=chain.evidence_ids,
                    transformation="relation-chain-projection",
                ),
            )
        )
        for index, member in enumerate(chain.member_refs):
            if member not in known_nodes:
                p.graph.nodes.append(
                    GraphNode(
                        id=member,
                        uri=canonical_concept_uri(p.base_uri, p.project_id, member),
                        kind="reference",
                        layer="laclau",
                        provenance=_prov(
                            source_id=p.source_id,
                            source_url=p.record.source_url,
                            run_id=p.run_key,
                            provenance_id=chain.provenance_id,
                            method="laclau-reference-placeholder",
                        ),
                    )
                )
                known_nodes.add(member)
            edge_id = f"{chain.chain_id}:{index}:{member}"
            p.graph.edges.append(
                GraphEdge(
                    id=edge_id,
                    uri=_edge_uri(p.base_uri, p.project_id, "chain-member", edge_id),
                    source=chain_node_id,
                    target=member,
                    kind="has-member",
                    layer="laclau",
                    directed=True,
                    assertion_kind="coded",
                    properties={"position": index, "chain_type": chain.chain_type},
                    provenance=_prov(
                        source_id=p.source_id,
                        source_url=p.record.source_url,
                        run_id=p.run_key,
                        provenance_id=chain.provenance_id,
                        method="laclau-discourse-analysis",
                        evidence_ids=chain.evidence_ids,
                        transformation="relation-chain-membership",
                    ),
                )
            )


def project_laclau_record(
    record: CanonicalRecord,
    *,
    project_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
    run_id: str | None = None,
) -> AnalyticalGraph:
    """Project current canonical Laclau analysis into the common graph contract."""
    run_key = run_id or f"laclau:{record.source_url}:{record.schema_version}"
    source_id = f"source:{record.source_url}"
    graph = AnalyticalGraph(
        project_id=project_id,
        base_uri=base_uri,
        metadata={"projection": "laclau", "canonical_schema_version": record.schema_version},
    )
    p = _LaclauProjection(
        record=record,
        graph=graph,
        project_id=project_id,
        base_uri=base_uri,
        run_key=run_key,
        source_id=source_id,
        provenance_by_id={item.provenance_id: item for item in record.provenance},
    )
    _project_source_node(p)
    _project_object_nodes(p)
    known_nodes = {node.id for node in graph.nodes}
    _project_relations(p, known_nodes)
    _project_chains(p, known_nodes)
    graph.validate_references()
    return graph


def _first_attr(value: Any, *names: str) -> Any:
    """The first non-empty attribute among ``names``.

    Two statement contracts reach this projection: the canonical interoperability one
    (``actor_label``/``evidence_id``/``review_status``) and the coded discourse-network one the AI26
    worker stores (``actor_name``/``proposition``/``validation_status``). Reading both keeps one
    projector honest for either caller instead of failing on a name that the other model lacks.
    """
    for name in names:
        candidate = getattr(value, name, None)
        if candidate:
            return candidate
    return None


def _statement_provenance_id(statement: Any) -> str | None:
    """Read a provenance id from the statement's provenance, whatever shape it takes."""
    provenance = getattr(statement, "provenance", None)
    if isinstance(provenance, Mapping):
        for key in ("provenance_id", "run_id", "id"):
            value = provenance.get(key)
            if value:
                return str(value)
    elif provenance is not None:
        for name in ("provenance_id", "run_id", "id"):
            value = getattr(provenance, name, None)
            if value:
                return str(value)
    direct = getattr(statement, "provenance_id", None)
    return str(direct) if direct else None


def _statement_evidence_ids(statement: Any) -> list[str]:
    """Evidence ids for a statement edge.

    The coded contract stores one EvidenceSpan rather than an id, so the span's own quote is what a
    reader can verify. Returning a stable digest keeps the reference resolvable instead of empty.
    """
    direct = getattr(statement, "evidence_id", None)
    if direct:
        return [str(direct)]
    span = getattr(statement, "evidence", None)
    quote = None
    if span is not None:
        quote = getattr(span, "quote", None) or getattr(span, "exact", None)
    if not quote:
        return []
    return ["sha256:" + hashlib.sha256(str(quote).encode("utf-8")).hexdigest()[:32]]


def _statement_text(statement: Any) -> str:
    return str(
        _first_attr(
            statement, "proposition", "original_concept_wording", "evidence_text", "concept_label"
        )
        or ""
    )


def project_dna(
    statements: Sequence[DiscourseStatement],
    *,
    project_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
    run_id: str | None = None,
) -> AnalyticalGraph:
    """Project DNA statements while reusing canonical actor identities."""
    graph = AnalyticalGraph(
        project_id=project_id,
        base_uri=base_uri,
        metadata={"projection": "dna", "phase": 2, "active": False},
    )
    seen: set[str] = set()
    for statement in statements:
        source_id = f"source:{statement.source_url}"
        if source_id not in seen:
            graph.nodes.append(
                GraphNode(
                    id=source_id,
                    uri=stable_uri(base_uri, project_id, "source", statement.source_url),
                    kind="source",
                    layer="source",
                    assertion_kind="empirical",
                    label=_first_attr(statement, "source_record_id", "source_document_id")
                    or statement.source_url,
                    provenance=_prov(
                        source_id=source_id,
                        source_url=statement.source_url,
                        run_id=run_id,
                        provenance_id=_statement_provenance_id(statement),
                        method="dna-source",
                    ),
                )
            )
            seen.add(source_id)
        if statement.actor_id not in seen:
            graph.nodes.append(
                GraphNode(
                    id=statement.actor_id,
                    uri=canonical_actor_uri(base_uri, project_id, statement.actor_id),
                    kind="actor",
                    layer="dna",
                    label=_first_attr(statement, "actor_name", "actor_label") or statement.actor_id,
                    assertion_kind="coded",
                    provenance=_prov(
                        source_id=source_id,
                        source_url=statement.source_url,
                        run_id=run_id,
                        provenance_id=_statement_provenance_id(statement),
                        method="discourse-network-analysis",
                        evidence_ids=_statement_evidence_ids(statement),
                    ),
                )
            )
            seen.add(statement.actor_id)
        if statement.concept_id not in seen:
            graph.nodes.append(
                GraphNode(
                    id=statement.concept_id,
                    uri=canonical_concept_uri(base_uri, project_id, statement.concept_id),
                    kind="dna-concept",
                    layer="dna",
                    label=statement.concept_label,
                    assertion_kind="coded",
                    provenance=_prov(
                        source_id=source_id,
                        source_url=statement.source_url,
                        run_id=run_id,
                        provenance_id=_statement_provenance_id(statement),
                        method="discourse-network-analysis",
                        evidence_ids=_statement_evidence_ids(statement),
                    ),
                )
            )
            seen.add(statement.concept_id)
        graph.nodes.append(
            GraphNode(
                id=statement.statement_id,
                uri=stable_uri(base_uri, project_id, "statement", statement.statement_id),
                kind="statement",
                layer="dna",
                label=_statement_text(statement),
                assertion_kind="coded",
                properties={
                    "qualifier": _first_attr(statement, "original_concept_wording", "qualifier"),
                    "confidence": statement.confidence,
                    "review_status": _first_attr(statement, "validation_status", "review_status"),
                    "timestamp": statement.timestamp.isoformat() if statement.timestamp else None,
                },
                provenance=_prov(
                    source_id=source_id,
                    source_url=statement.source_url,
                    run_id=run_id,
                    provenance_id=_statement_provenance_id(statement),
                    method="discourse-network-analysis",
                    evidence_ids=_statement_evidence_ids(statement),
                    transformation="dna-statement-projection",
                ),
                valid_from=statement.timestamp,
            )
        )
        for kind, src, dst in (
            ("actor-statement", statement.actor_id, statement.statement_id),
            ("statement-concept", statement.statement_id, statement.concept_id),
            ("statement-source", statement.statement_id, source_id),
        ):
            edge_id = f"{statement.statement_id}:{kind}"
            graph.edges.append(
                GraphEdge(
                    id=edge_id,
                    uri=_edge_uri(base_uri, project_id, "dna", edge_id),
                    source=src,
                    target=dst,
                    kind=kind,
                    layer="dna",
                    assertion_kind="coded",
                    properties={
                        "qualifier": _first_attr(statement, "original_concept_wording", "qualifier")
                    },
                    provenance=_prov(
                        source_id=source_id,
                        source_url=statement.source_url,
                        run_id=run_id,
                        provenance_id=_statement_provenance_id(statement),
                        method="discourse-network-analysis",
                        evidence_ids=_statement_evidence_ids(statement),
                    ),
                    valid_from=statement.timestamp,
                )
            )
    graph.validate_references()
    return graph


@dataclass
class _SnaProjection:
    """One SNA snapshot being projected: its graph, identifiers and the endpoints already seen."""

    graph: AnalyticalGraph
    project_id: str
    base_uri: str
    run_id: str | None
    seen: set[str]
    by_relation: dict[str, SNARelation]


def _add_sna_relations(p: _SnaProjection, relations: Sequence[SNARelation]) -> None:
    """Add a source and actor node once per endpoint, and one edge per SNA relation."""
    for relation in relations:
        source_id = f"source:{relation.source_url}"
        if source_id not in p.seen:
            p.graph.nodes.append(
                GraphNode(
                    id=source_id,
                    uri=stable_uri(p.base_uri, p.project_id, "source", relation.source_url),
                    kind="source",
                    layer="source",
                    assertion_kind="empirical",
                    provenance=_prov(
                        source_id=source_id,
                        source_url=relation.source_url,
                        run_id=p.run_id,
                        provenance_id=relation.provenance_id,
                        method="social-network-source",
                    ),
                )
            )
            p.seen.add(source_id)
        for actor_id in (relation.source_actor_id, relation.target_actor_id):
            if actor_id not in p.seen:
                p.graph.nodes.append(
                    GraphNode(
                        id=actor_id,
                        uri=canonical_actor_uri(p.base_uri, p.project_id, actor_id),
                        kind="actor",
                        layer="sna",
                        assertion_kind="empirical",
                        provenance=_prov(
                            source_id=source_id,
                            source_url=relation.source_url,
                            run_id=p.run_id,
                            provenance_id=relation.provenance_id,
                            method="social-network-relation",
                        ),
                    )
                )
                p.seen.add(actor_id)
        p.graph.edges.append(
            GraphEdge(
                id=relation.relation_id,
                uri=_edge_uri(p.base_uri, p.project_id, "sna", relation.relation_id),
                source=relation.source_actor_id,
                target=relation.target_actor_id,
                kind=relation.relation_type,
                layer="sna",
                directed=relation.directed,
                weight=relation.weight,
                assertion_kind="empirical",
                properties={"platform": relation.platform, **relation.properties},
                provenance=_prov(
                    source_id=source_id,
                    source_url=relation.source_url,
                    run_id=p.run_id,
                    provenance_id=relation.provenance_id,
                    method="social-network-relation",
                    evidence_ids=relation.evidence_ids,
                ),
                valid_from=relation.timestamp,
            )
        )


def _add_sna_derived(p: _SnaProjection, derived: Sequence[SNADerivedResult]) -> None:
    """Add each derived result: its target node, the result node and the describes edge."""
    for result in derived:
        if result.actor_id:
            target_id = result.actor_id
            if target_id not in p.seen:
                p.graph.nodes.append(
                    GraphNode(
                        id=target_id,
                        uri=canonical_actor_uri(p.base_uri, p.project_id, target_id),
                        kind="actor",
                        layer="sna",
                        assertion_kind="empirical",
                        provenance=_prov(
                            source_id="derived:sna",
                            source_url=None,
                            run_id=p.run_id,
                            provenance_id=result.provenance_id,
                            method=result.method,
                        ),
                    )
                )
                p.seen.add(target_id)
        else:
            target_id = f"community:{result.community_id}"
            if target_id not in p.seen:
                p.graph.nodes.append(
                    GraphNode(
                        id=target_id,
                        uri=stable_uri(
                            p.base_uri,
                            p.project_id,
                            "community",
                            result.community_id or result.result_id,
                        ),
                        kind="community",
                        layer="sna",
                        assertion_kind="graph-statistical",
                        provenance=_prov(
                            source_id="derived:sna",
                            source_url=None,
                            run_id=p.run_id,
                            provenance_id=result.provenance_id,
                            method=result.method,
                        ),
                        valid_from=result.window_start,
                        valid_to=result.window_end,
                        snapshot_id=result.snapshot_id,
                    )
                )
                p.seen.add(target_id)
        result_node = f"derived:{result.result_id}"
        relation_sources = [
            p.by_relation[rid].source_url
            for rid in result.source_relation_ids
            if rid in p.by_relation
        ]
        p.graph.nodes.append(
            GraphNode(
                id=result_node,
                uri=stable_uri(p.base_uri, p.project_id, "sna-result", result.result_id),
                kind=f"derived-{result.metric}",
                layer="sna",
                assertion_kind="graph-statistical",
                properties={"value": result.value, "parameters": result.parameters},
                provenance=_prov(
                    source_id="derived:sna",
                    source_url=relation_sources[0] if relation_sources else None,
                    run_id=p.run_id,
                    provenance_id=result.provenance_id,
                    method=result.method,
                    transformation="graph-statistical-analysis",
                ),
                valid_from=result.window_start,
                valid_to=result.window_end,
                snapshot_id=result.snapshot_id,
            )
        )
        edge_id = f"{result.result_id}:describes"
        p.graph.edges.append(
            GraphEdge(
                id=edge_id,
                uri=_edge_uri(p.base_uri, p.project_id, "sna-derived", edge_id),
                source=result_node,
                target=target_id,
                kind="describes",
                layer="sna",
                assertion_kind="graph-statistical",
                properties={
                    "metric": result.metric,
                    "source_relation_ids": result.source_relation_ids,
                },
                provenance=_prov(
                    source_id="derived:sna",
                    source_url=relation_sources[0] if relation_sources else None,
                    run_id=p.run_id,
                    provenance_id=result.provenance_id,
                    method=result.method,
                    transformation="graph-statistical-analysis",
                ),
                valid_from=result.window_start,
                valid_to=result.window_end,
                snapshot_id=result.snapshot_id,
            )
        )


def project_sna(
    relations: Sequence[SNARelation],
    derived: Sequence[SNADerivedResult] = (),
    *,
    project_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
    run_id: str | None = None,
) -> AnalyticalGraph:
    """Project empirical SNA relations plus snapshot-scoped derived results."""
    graph = AnalyticalGraph(
        project_id=project_id,
        base_uri=base_uri,
        metadata={"projection": "sna", "phase": 2, "active": False},
    )
    p = _SnaProjection(
        graph=graph,
        project_id=project_id,
        base_uri=base_uri,
        run_id=run_id,
        seen=set(),
        by_relation={relation.relation_id: relation for relation in relations},
    )
    _add_sna_relations(p, relations)
    _add_sna_derived(p, derived)
    graph.validate_references()
    return graph


def merge_graphs(*graphs: AnalyticalGraph) -> AnalyticalGraph:
    """Merge graphs belonging to one project, rejecting conflicting semantic identities instead of overwriting them."""
    if not graphs:
        raise ValueError("At least one graph is required")
    project_id, base_uri = graphs[0].project_id, graphs[0].base_uri
    if any(g.project_id != project_id or g.base_uri != base_uri for g in graphs):
        raise ValueError("Graphs must share project_id and base_uri")
    node_map: dict[str, GraphNode] = {}
    edge_map: dict[str, GraphEdge] = {}
    for graph in graphs:
        for node in graph.nodes:
            existing = node_map.get(node.id)
            if existing and existing.uri != node.uri:
                raise ValueError(f"Semantic identity conflict for node {node.id}")
            if not existing or existing.layer == "source":
                node_map[node.id] = node
        for edge in graph.edges:
            existing = edge_map.get(edge.id)
            if existing and existing.model_dump() != edge.model_dump():
                raise ValueError(f"Edge identity conflict for {edge.id}")
            edge_map[edge.id] = edge
    merged = AnalyticalGraph(
        project_id=project_id,
        base_uri=base_uri,
        nodes=list(node_map.values()),
        edges=list(edge_map.values()),
        metadata={
            "projection": "cross-layer",
            "components": [g.metadata.get("projection") for g in graphs],
        },
    )
    merged.validate_references()
    return merged
