"""Social network analysis: which actors are mentioned together (#675).

Same shape as the discourse network, with people and organisations as nodes. An edge here means "these
two were named in the same document", which is a **co-mention**, not a relationship. It is a reading
aid: it shows where to look, and it cannot tell you whether two actors agree, oppose each other, or
simply appeared in the same article.

Actors are declared by the researcher. Nothing is inferred from party membership, and two actors who
share a party get no edge for that reason alone.
"""

from __future__ import annotations

from ..common import Document, co_occurrence, documents_with


def build_social_network(
    documents: list[Document],
    actors: list[str],
    *,
    field: str = "phase_2",
    minimum_weight: int = 1,
) -> dict:
    """Return ``{"nodes": [...], "edges": [...], "declared_actors": [...], "note": ...}``."""
    weights = co_occurrence(documents, actors, field)
    edges = [
        {
            "source": left,
            "target": right,
            "weight": weight,
            "documents": documents_with(documents, [left, right], field),
        }
        for (left, right), weight in sorted(weights.items(), key=lambda item: (-item[1], item[0]))
        if weight >= minimum_weight
    ]
    nodes = [
        {"id": name, "documents": len(documents_with(documents, [name], field))} for name in actors
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "declared_actors": list(actors),
        "field": field,
        "documents": len(documents),
        "note": "an edge is a co-mention in one document, not a relationship",
    }
