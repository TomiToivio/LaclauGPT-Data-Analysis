"""Optional graph-RAG context for Phase 2 (#802).

Phase 2 can be given a short, read-only view of what the project graph already knows about the
entities a document mentions — earlier phases coded the same actor, demand or signifier — so the
model is not asked to re-derive context from one source alone.

Rules that keep this honest:

* **Disabled by default.** No graph is queried unless the FalkorDB client is enabled.
* **Read-only.** All queries pass through ``ensure_read_only`` in ``falkordb_graph``.
* **Bounded.** A fixed LIMIT and a row cap; a long answer is worse than a short one here.
* **Never evidence.** Rows become ``context`` lines, not ``source_text`` evidence: the Phase 2
  validator refuses evidence IDs the input record did not supply, so graph material can inform
  the reading but cannot be cited as if it came from the source.
"""

from __future__ import annotations

from typing import Any

MAX_LABELS = 8
CONTEXT_LIMIT = 5

_CONTEXT_CYPHER = """
MATCH (n)-[r]-(m)
WHERE toLower(n.name) IN $labels
RETURN type(r) AS relation, coalesce(m.name, labels(m)[0]) AS neighbor, labels(m)[0] AS kind
LIMIT $limit
"""


def context_for(
    client: Any, labels: list[str], *, limit: int = CONTEXT_LIMIT
) -> list[dict[str, Any]]:
    """Graph rows about the given entity labels, or an empty list when the graph is off."""
    wanted = sorted({str(label).strip().casefold() for label in labels if str(label or "").strip()})
    if not wanted:
        return []
    wanted = wanted[:MAX_LABELS]
    try:
        rows = client.query(_CONTEXT_CYPHER, {"labels": wanted, "limit": limit}, max_rows=limit)
    except Exception:  # noqa: BLE001 - context is an enhancement; its absence must not fail a run
        return []
    context: list[dict[str, Any]] = []
    for row in rows:
        context.append(
            {
                "relation": str(row.get("relation") or ""),
                "neighbor": str(row.get("neighbor") or ""),
                "summary": f"{row.get('neighbor') or 'neighbour'} —{row.get('relation') or 'related-to'}→",
            }
        )
    return context


def render_context(context: list[dict[str, Any]]) -> str:
    """The prompt block. Empty string when there is nothing to say."""
    if not context:
        return ""
    lines = [f"- {item['summary']}" for item in context if item.get("summary")]
    if not lines:
        return ""
    return (
        "Prior project context (read-only, from earlier analyses; not evidence for this source):\n"
        + "\n".join(lines)
    )
