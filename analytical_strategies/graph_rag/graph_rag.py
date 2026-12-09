"""Optional, read-only Graph RAG evaluation; no model or database connection at import."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from laclaugpt_data_analysis.knowledge_graph import SQLiteGraphStore
from laclaugpt_data_analysis.stage3.rag.query import GraphRAGRetriever

SDK_VERSION = "1.7.1"


def validate_scope(project_id: str, top_k: int) -> None:
    if not project_id.strip() or project_id.casefold().startswith("ep24"):
        raise ValueError("An explicitly authorized non-EP24 project is required")
    if not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20")


def local_retrieve(
    *, enabled: bool = False, project_id: str, path: Path, question: str, top_k: int = 10
) -> dict[str, Any]:
    if not enabled:
        return {"status": "disabled", "hits": []}
    validate_scope(project_id, top_k)
    if not path.is_file():
        raise FileNotFoundError("Graph snapshot does not exist")
    graph = SQLiteGraphStore(path).read(project_id)
    if graph.project_id != project_id:
        raise ValueError("Graph project mismatch")
    graph.validate_references()
    context = GraphRAGRetriever(graph, enabled=True).retrieve(question, top_k=top_k)
    nodes = {node.id: node for node in graph.nodes}
    hits = []
    for item in context.items:
        node = nodes[item.metadata["graph_node_id"]]
        if node.provenance.source_url:
            hits.append({
                "source_url": node.provenance.source_url,
                "node_id": node.id,
                "evidence_ids": node.provenance.evidence_ids,
                "label": node.label,
                "score": item.score,
            })
    return {
        "status": "ok" if hits else "insufficient_context",
        "backend": "sqlite_lexical",
        "project_id": project_id,
        "review_status": "provisional",
        "index_version": context.audit.index_version,
        "hits": hits,
    }


async def sdk_retrieve(
    *, enabled: bool = False, project_id: str, session: Any,
    document_sources: dict[str, str], question: str, top_k: int = 10,
) -> dict[str, Any]:
    """Accept only a caller-authorized, isolated SDK session and document manifest.

    The caller must enforce credentials, graph isolation and approved providers.
    Do not expose SDK-generated facts, entities or relations as source evidence.
    """
    if not enabled:
        return {"status": "disabled", "hits": []}
    validate_scope(project_id, top_k)
    result = await asyncio.wait_for(
        session.retrieve(question, top_k=top_k, expand_hops=1, include_chunks=True),
        timeout=60,
    )
    hits = []
    for chunk in result.chunks[:top_k]:
        source_url = document_sources.get(chunk.document_id)
        if not source_url:
            raise ValueError("SDK returned a document outside the authorized manifest")
        hits.append({
            "source_url": source_url,
            "document_id": chunk.document_id,
            "chunk_id": chunk.chunk_id,
            "text": chunk.text[:2000],
        })
    return {
        "status": "ok" if hits else "insufficient_context",
        "backend": "falkordb_sdk",
        "sdk_target_version": SDK_VERSION,
        "project_id": project_id,
        "review_status": "provisional",
        "hits": hits,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enabled", action="store_true")
    parser.add_argument("--project", required=True)
    parser.add_argument("--sqlite", type=Path, required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()
    result = local_retrieve(
        enabled=args.enabled, project_id=args.project, path=args.sqlite,
        question=args.question, top_k=args.top_k,
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
