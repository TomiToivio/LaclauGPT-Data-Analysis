"""Fail-closed project scoping for local graph retrieval (#825).

The retriever used to write ``filters`` into its audit and then search the whole graph, so a caller filtering
``project_id="ai26"`` could receive nodes from any project in the graph. The audit made the call *look* scoped,
which is worse than no filter at all: the record of the request claimed a restriction that was never applied.

Two rules now hold, and both are structural rather than advisory:

1. **A search needs a scope.** A retriever with no authorised project returns nothing and says ``unscoped``.
   Silence is not an empty corpus; it is a refusal.
2. **A mismatched scope returns nothing.** If the caller's project and the graph's project disagree, the
   result is ``scope_mismatch`` and no items — never "closest match" and never the union.

Remaining filters are applied per node with the same fail-closed logic: a node that does not record the
filtered field is *excluded*, because "unknown" is not "matches".
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: Node attributes a filter may address. Anything else is refused rather than silently ignored, so a typo in a
#: filter name cannot quietly widen a query.
FILTERABLE_NODE_FIELDS: frozenset[str] = frozenset(
    {"kind", "layer", "assertion_kind", "snapshot_id"}
)


def node_matches(node: Any, filters: Mapping[str, Any]) -> bool:
    """True only when every non-project filter matches a value the node actually records."""
    for key, expected in filters.items():
        if key == "project_id":
            continue
        if key not in FILTERABLE_NODE_FIELDS:
            return False
        actual = getattr(node, key, None)
        if actual is None:
            return False
        if isinstance(expected, list | tuple | set | frozenset):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def scope_status(
    *, requested_project: str | None, graph_project: str, filters: Mapping[str, Any]
) -> str:
    """Return ``ok``, ``unscoped`` or ``scope_mismatch`` for one retrieval call."""
    filtered = filters.get("project_id")
    if (
        filtered is not None
        and str(filtered).strip().casefold() != str(graph_project).strip().casefold()
    ):
        return "scope_mismatch"
    authorised = requested_project if requested_project is not None else filtered
    if authorised is None or not str(authorised).strip():
        return "unscoped"
    if str(authorised).strip().casefold() != str(graph_project).strip().casefold():
        return "scope_mismatch"
    return "ok"
