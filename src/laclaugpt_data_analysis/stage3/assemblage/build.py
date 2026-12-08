"""Project a knot into the existing analytical graph contract (#758).

The graph is a derived representation.  It uses the existing ``AnalyticalGraph``
model and keeps ``layer="cross-layer"`` with an explicit
``assemblage_layer`` marker, so old consumers and graph schema version 1.0.0 keep
working.  No graph database is contacted here.
"""

from __future__ import annotations

from ...knowledge_graph import AnalyticalGraph, GraphEdge, GraphNode, GraphProvenance
from ...rdf import DEFAULT_RESOURCE_BASE, stable_uri
from ..knot.schema import KnotAnalysis


def _prov(
    *,
    source_ids: list[str],
    run_id: str,
    method: str,
    evidence_ids: list[str],
    transformation: str,
) -> GraphProvenance:
    source_url = next(
        (item for item in source_ids if item.startswith(("http://", "https://"))), None
    )
    return GraphProvenance(
        source_id=source_ids[0] if source_ids else "stage3:unknown",
        source_url=source_url,
        run_id=run_id,
        method=method,
        evidence_ids=list(evidence_ids),
        transformation=transformation,
    )


def build_assemblage_graph(
    knot: KnotAnalysis,
    *,
    project_id: str,
    run_id: str,
    base_uri: str = DEFAULT_RESOURCE_BASE,
) -> AnalyticalGraph:
    """Build an assemblage graph with heterogeneous nodes and typed relations."""
    graph = AnalyticalGraph(
        project_id=project_id,
        base_uri=base_uri,
        metadata={
            "representation": "assemblage",
            "assemblage_layer": True,
            "knot_schema": "stage3-knot-v1",
            "limitations": list(knot.limitations),
        },
    )
    for component in knot.components:
        graph.nodes.append(
            GraphNode(
                id=component.component_id,
                uri=stable_uri(
                    base_uri, project_id, "assemblage-component", component.component_id
                ),
                kind=component.kind,
                layer="cross-layer",
                label=component.label,
                assertion_kind=component.assertion_kind,
                properties={
                    "roles": list(component.roles),
                    "capacities": list(component.capacities),
                    "source_ids": list(component.source_ids),
                    "knot_component": True,
                },
                provenance=_prov(
                    source_ids=component.source_ids,
                    run_id=run_id,
                    method="stage3-knot-component",
                    evidence_ids=component.evidence_ids,
                    transformation="knot-component-to-graph-node",
                ),
            )
        )

    for relation in knot.relations:
        graph.edges.append(
            GraphEdge(
                id=relation.relation_id,
                uri=stable_uri(base_uri, project_id, "assemblage-relation", relation.relation_id),
                source=relation.source,
                target=relation.target,
                kind=relation.kind,
                layer="cross-layer",
                assertion_kind=relation.assertion_kind,
                properties={
                    "interpretation": relation.interpretation,
                    "source_ids": list(relation.source_ids),
                },
                provenance=_prov(
                    source_ids=list(relation.source_ids),
                    run_id=run_id,
                    method="stage3-knot-relation",
                    evidence_ids=relation.evidence_ids,
                    transformation="knot-relation-to-graph-edge",
                ),
                valid_from=relation.valid_from,
                valid_to=relation.valid_to,
            )
        )

    for assemblage in knot.assemblages:
        graph.nodes.append(
            GraphNode(
                id=assemblage.assemblage_id,
                uri=stable_uri(base_uri, project_id, "assemblage", assemblage.assemblage_id),
                kind="assemblage",
                layer="cross-layer",
                label=assemblage.label,
                assertion_kind=assemblage.assertion_kind,
                properties={
                    "description": assemblage.description,
                    "source_ids": list(assemblage.source_ids),
                    "provisional": assemblage.assertion_kind == "model-derived",
                },
                provenance=_prov(
                    source_ids=list(assemblage.source_ids),
                    run_id=run_id,
                    method="stage3-assemblage-membership",
                    evidence_ids=assemblage.evidence_ids,
                    transformation="knot-assemblage-to-graph-node",
                ),
                valid_from=assemblage.valid_from,
                valid_to=assemblage.valid_to,
            )
        )
        for component_id in assemblage.component_ids:
            edge_id = f"member-of:{assemblage.assemblage_id}:{component_id}"
            graph.edges.append(
                GraphEdge(
                    id=edge_id,
                    uri=stable_uri(base_uri, project_id, "assemblage-membership", edge_id),
                    source=component_id,
                    target=assemblage.assemblage_id,
                    kind="member-of",
                    layer="cross-layer",
                    assertion_kind=assemblage.assertion_kind,
                    properties={"membership": "provisional"},
                    provenance=_prov(
                        source_ids=list(assemblage.source_ids),
                        run_id=run_id,
                        method="stage3-assemblage-membership",
                        evidence_ids=assemblage.evidence_ids,
                        transformation="knot-membership-to-graph-edge",
                    ),
                    valid_from=assemblage.valid_from,
                    valid_to=assemblage.valid_to,
                )
            )
        for parent_id in assemblage.parent_ids:
            edge_id = f"nested-in:{assemblage.assemblage_id}:{parent_id}"
            graph.edges.append(
                GraphEdge(
                    id=edge_id,
                    uri=stable_uri(base_uri, project_id, "assemblage-nesting", edge_id),
                    source=assemblage.assemblage_id,
                    target=parent_id,
                    kind="nested-in",
                    layer="cross-layer",
                    assertion_kind=assemblage.assertion_kind,
                    provenance=_prov(
                        source_ids=list(assemblage.source_ids),
                        run_id=run_id,
                        method="stage3-assemblage-nesting",
                        evidence_ids=assemblage.evidence_ids,
                        transformation="knot-nesting-to-graph-edge",
                    ),
                )
            )
        for other_id in assemblage.overlaps_with:
            edge_id = f"overlaps-with:{assemblage.assemblage_id}:{other_id}"
            graph.edges.append(
                GraphEdge(
                    id=edge_id,
                    uri=stable_uri(base_uri, project_id, "assemblage-overlap", edge_id),
                    source=assemblage.assemblage_id,
                    target=other_id,
                    kind="overlaps-with",
                    layer="cross-layer",
                    directed=False,
                    assertion_kind=assemblage.assertion_kind,
                    provenance=_prov(
                        source_ids=list(assemblage.source_ids),
                        run_id=run_id,
                        method="stage3-assemblage-overlap",
                        evidence_ids=assemblage.evidence_ids,
                        transformation="knot-overlap-to-graph-edge",
                    ),
                )
            )
    graph.validate_references()
    return graph
