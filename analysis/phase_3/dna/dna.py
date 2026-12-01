"""Discourse network analysis: which signifiers are talked about together (#675).

A discourse network is a graph whose nodes are the signifiers a researcher has declared — "tekoäly",
"kilpailukyky", "perusoikeudet" — and whose edges count how many documents mention both. It is the
simplest honest version of DNA: no clustering, no community detection, no centrality claim. Those are
analysis decisions a researcher should make after reading the graph, not defaults hidden in code.

The vocabulary is declared, never inferred. `quoted_phrases()` can suggest candidates, and choosing
from them is the researcher's job.
"""

from __future__ import annotations

from ..common import Document, co_occurrence, documents_with


def build_discourse_network(
    documents: list[Document],
    signifiers: list[str],
    *,
    field: str = "phase_2",
    minimum_weight: int = 1,
) -> dict:
    """Return ``{"nodes": [...], "edges": [...], "declared_signifiers": [...], "documents": n}``.

    ``field`` is which analysis to read: ``phase_2`` (the Laclauian reading, the default) or
    ``phase_1`` (the social-semiotic description). ``minimum_weight`` drops weak edges so a graph of a
    large corpus stays readable — and because a connection seen once is often a coincidence.
    """
    weights = co_occurrence(documents, signifiers, field)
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
        {
            "id": name,
            "documents": len(documents_with(documents, [name], field)),
        }
        for name in signifiers
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "declared_signifiers": list(signifiers),
        "field": field,
        "documents": len(documents),
    }
