"""Discourse Graphs analytical strategy — optional, disabled by default (#259).

An exchange projection: empirical records, candidate interpretations and research synthesis are exported into
the Discourse Graphs vocabulary without asserting that the two ontologies agree. See
``analytical_strategies/discourse_graphs.md`` for the crosswalk and its explicit non-equivalences.
"""

from __future__ import annotations

from .build import build_discourse_graph
from .export_obsidian import export_vault
from .schema import DiscourseGraph, DiscourseGraphEdge, DiscourseGraphNode

__all__ = [
    "DiscourseGraph",
    "DiscourseGraphEdge",
    "DiscourseGraphNode",
    "build_discourse_graph",
    "export_vault",
]
