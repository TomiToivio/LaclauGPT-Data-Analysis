"""FalkorDB export boundary: optional, lazy and disabled by default (#758)."""

from __future__ import annotations

from typing import Any

from ...knowledge_graph import AnalyticalGraph


class FalkorDBUnavailable(RuntimeError):
    """FalkorDB was requested but is not installed or not enabled."""


def export_graph(graph: AnalyticalGraph, *, graph_name: str, client: Any = None) -> int:
    """Write a graph to FalkorDB only when a client is explicitly supplied.

    No connection is opened here.  A caller must opt in, provide a client, and
    handle failures outside the core pipeline.  EP24 is refused by the config
    validator before this function can be reached.
    """
    if client is None:
        raise FalkorDBUnavailable(
            "FalkorDB export is disabled; supply an explicit client to enable it"
        )
    if not graph.nodes:
        return 0
    if not hasattr(client, "query"):
        raise FalkorDBUnavailable("FalkorDB client does not implement query()")
    # The caller owns authentication, connection lifetime and batching.  These
    # are deliberately simple MERGE statements, not a schema migration.
    for node in graph.nodes:
        client.query(
            "MERGE (n:Stage3Node {id: $id}) SET n.label = $label, n.kind = $kind",
            {"id": node.id, "label": node.label or node.id, "kind": node.kind},
        )
    for edge in graph.edges:
        client.query(
            "MATCH (a:Stage3Node {id: $source}), (b:Stage3Node {id: $target}) "
            "MERGE (a)-[r:STAGE3_REL {id: $id}]->(b) SET r.kind = $kind",
            {
                "id": edge.id,
                "source": edge.source,
                "target": edge.target,
                "kind": edge.kind,
            },
        )
    return len(graph.nodes)
