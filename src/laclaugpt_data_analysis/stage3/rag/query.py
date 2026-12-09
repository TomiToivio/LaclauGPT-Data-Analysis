"""Attributable local GraphRAG over a derived assemblage graph (#758).

This is a retrieval boundary, not a new evidence source.  It returns canonical
source identifiers and graph paths; a caller may render them as explicitly
labelled Stage 3 enrichment.  It cannot rewrite Stage 1/2 analysis.
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from ...knowledge_graph import AnalyticalGraph
from ...rag import RetrievalAudit, RetrievalContext, RetrievalItem
from .scope import node_matches, scope_status

_LOCAL_INDEX_VERSION = "stage3-graph-local-v1"


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[\wÀ-ÿ]+", text.casefold()) if len(token) > 1}


class LocalGraphIndex:
    """Small deterministic term index over graph node labels and properties."""

    def __init__(self, graph: AnalyticalGraph) -> None:
        self.graph = graph
        self._nodes = {node.id: node for node in graph.nodes}

    def _canonical_id(self, node) -> str:
        source_ids = node.properties.get("source_ids") if node.properties else None
        if isinstance(source_ids, list) and source_ids:
            return str(source_ids[0])
        return node.provenance.source_url or node.id

    def search(
        self, query: str, *, top_k: int = 10, filters: Mapping[str, Any] | None = None
    ) -> list[RetrievalItem]:
        wanted = _tokens(query)
        if not wanted:
            return []
        active = dict(filters or {})
        scored: list[tuple[float, RetrievalItem]] = []
        for node in self.graph.nodes:
            if active and not node_matches(node, active):
                continue
            text = " ".join(
                str(value)
                for value in (node.label, node.kind, node.properties.get("roles", ""))
                if value
            )
            overlap = len(wanted & _tokens(text))
            if not overlap:
                continue
            score = overlap / math.sqrt(max(1, len(wanted)))
            scored.append(
                (
                    score,
                    RetrievalItem(
                        canonical_id=self._canonical_id(node),
                        text=node.label or node.id,
                        score=score,
                        metadata={
                            "graph_node_id": node.id,
                            "node_kind": node.kind,
                            "source_ids": list(node.properties.get("source_ids") or []),
                        },
                        graph_path=[node.id],
                    ),
                )
            )
        scored.sort(key=lambda item: (-item[0], item[1].canonical_id))
        return [item for _, item in scored[:top_k]]


class GraphRAGRetriever:
    """Disabled-by-default retrieval with an audit on every call."""

    def __init__(
        self,
        graph: AnalyticalGraph,
        *,
        enabled: bool = False,
        index_version: str = _LOCAL_INDEX_VERSION,
        authorized_project_id: str | None = None,
    ) -> None:
        self.graph = graph
        self.enabled = enabled
        self.index_version = index_version
        #: The project this caller is entitled to read. ``None`` means "say so and return nothing", never
        #: "read everything" (#825).
        self.authorized_project_id = authorized_project_id
        self.index = LocalGraphIndex(graph) if enabled else None

    def retrieve(
        self, query: str, *, top_k: int = 10, filters: Mapping[str, object] | None = None
    ) -> RetrievalContext:
        filters_dict = dict(filters or {})
        if not self.enabled:
            return self._context([], method="graph-local", filters=filters_dict, status="disabled")

        status = scope_status(
            requested_project=self.authorized_project_id,
            graph_project=self.graph.project_id,
            filters=filters_dict,
        )
        if status != "ok":
            # Fail closed and say why. Returning the whole graph here is the bug this exists to prevent.
            return self._context([], method="graph-local", filters=filters_dict, status=status)

        items = self.index.search(query, top_k=top_k, filters=filters_dict) if self.index else []
        return self._context(items, method="graph-local", filters=filters_dict)

    def _context(
        self,
        items: list[RetrievalItem],
        *,
        method: str,
        filters: dict[str, object],
        status: str = "ok",
    ) -> RetrievalContext:
        return RetrievalContext(
            items=items,
            audit=RetrievalAudit(
                request_id=str(uuid.uuid4()),
                method=method,
                filters=filters,
                selected_canonical_ids=[item.canonical_id for item in items],
                scores={item.canonical_id: item.score for item in items if item.score is not None},
                graph_paths={item.canonical_id: list(item.graph_path) for item in items},
                embedding_model="",
                index_version=self.index_version,
                timestamp=datetime.now(UTC).isoformat(),
                context_size=sum(len(item.text) for item in items),
                status=status,
            ),
        )
