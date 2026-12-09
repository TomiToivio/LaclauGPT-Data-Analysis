"""Optional, read-only graph retrieval for strategies — advisory context, not evidence.

The repository already has the retrieval contract this needs (:mod:`..rag`): backends behind
``RetrievalBackend``, every call returning a ``RetrievalContext`` whose audit says ``ok``,
``disabled`` or ``unavailable``. This module only decides *whether* a strategy may use it and maps the
outcome into the result envelope, so that three states stay distinguishable:

* the tool was not enabled — ``status="disabled"``, and the run is exactly what it would have been;
* the tool answered — identifiers and scores are kept, texts are not stored in the envelope;
* the tool was enabled but did not answer — ``status="unavailable"`` with the failure class, never a
  silent empty context that reads like "the graph had nothing to say".

Retrieval is scoped to one project by construction (the Mongo backend reads
``{project}__rag_records``), and the query is derived from the record's own title and summary. A
model never generates the query, so no model output can steer a database call.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

from .contract import GraphContext

#: Characters of the record's own text used as the retrieval query. Bounded because the backends
#: treat the query as a term bag, and a whole article makes every query match everything.
QUERY_CHARS = 400


@dataclass(frozen=True)
class RetrievalOutcome:
    """What retrieval produced: the envelope-visible context plus the renderable text for the prompt."""

    context: GraphContext
    rendered: str = ""

    @property
    def required_but_unavailable(self) -> bool:
        return self.context.status == "unavailable"


def _query(item_text: str, title: str) -> str:
    text = " ".join(part for part in (title, item_text) if part).strip()
    return text[:QUERY_CHARS]


class SDKGraphRAGSession(Protocol):
    """Minimal adapter surface for a caller-owned FalkorDB GraphRAG session.

    The SDK is never imported here and no default provider is selected. A caller must construct the
    session, keep it read-only and project-scoped, and pass it explicitly.
    """

    def retrieve(self, query: str, *, top_k: int) -> Any: ...


def _context_outcome(context: Any, *, mode: str, top_k: int) -> RetrievalOutcome:
    audit = context.audit
    status = "ok" if audit.status == "ok" else "unavailable"
    return RetrievalOutcome(
        context=GraphContext(
            status=status,
            mode=str(audit.method or mode),
            hits=list(audit.selected_canonical_ids)[:top_k],
            detail=str(audit.warning or "") if status == "unavailable" else "",
        ),
        rendered=context.render(max_chars=6_000),
    )


def _sqlite_outcome(settings: Any, *, query: str) -> RetrievalOutcome:
    """Read one project's local AnalyticalGraph snapshot through the existing graph contract."""
    from ..knowledge_graph import SQLiteGraphStore
    from ..stage3.rag.query import GraphRAGRetriever

    tools = settings.tools
    try:
        snapshot_path = settings.resolve_path(tools.graph_rag_sqlite_path)
        graph = SQLiteGraphStore(snapshot_path).read(settings.project_id)
        context = GraphRAGRetriever(
            graph,
            enabled=True,
            authorized_project_id=settings.project_id,
        ).retrieve(query, top_k=tools.graph_rag_top_k)
    except Exception as exc:  # noqa: BLE001 - missing snapshot is unavailable, not empty
        return RetrievalOutcome(
            context=GraphContext(
                status="unavailable",
                mode="graph-local",
                detail=type(exc).__name__,
            )
        )
    return _context_outcome(context, mode="graph-local", top_k=tools.graph_rag_top_k)


def _sdk_outcome(
    settings: Any, *, query: str, session: SDKGraphRAGSession | None
) -> RetrievalOutcome:
    """Normalise a caller-supplied SDK result without trusting generated prose as evidence."""
    tools = settings.tools
    if session is None:
        return RetrievalOutcome(
            context=GraphContext(
                status="unavailable",
                mode="sdk",
                detail="no SDK session supplied",
            )
        )
    try:
        result = session.retrieve(query, top_k=tools.graph_rag_top_k)
    except Exception as exc:  # noqa: BLE001
        return RetrievalOutcome(
            context=GraphContext(status="unavailable", mode="sdk", detail=type(exc).__name__)
        )
    items = getattr(result, "items", result)
    if not isinstance(items, list | tuple):
        return RetrievalOutcome(
            context=GraphContext(
                status="unavailable", mode="sdk", detail="SDK result has no item list"
            )
        )
    hits: list[str] = []
    rendered: list[str] = []
    for item in items[: tools.graph_rag_top_k]:
        if isinstance(item, dict):
            canonical_id = str(item.get("canonical_id") or item.get("source_id") or "")
            text = str(item.get("text") or "")
        else:
            canonical_id = str(getattr(item, "canonical_id", "") or "")
            text = str(getattr(item, "text", "") or "")
        if not canonical_id:
            continue
        hits.append(canonical_id)
        if text:
            rendered.append(f"[GraphRAG source={canonical_id}]\n{text}")
    return RetrievalOutcome(
        context=GraphContext(status="ok", mode="sdk", hits=hits),
        rendered="\n".join(rendered)[:6_000],
    )


def _backend(settings: Any) -> Any:
    """Build the project-scoped backend, importing it lazily so a disabled tool costs nothing."""
    from ..mongodb_rag import MongoRetrievalBackend

    uri = os.getenv("LACLAUGPT_MONGODB_URI") or os.getenv("LACLAUGPT_MONGO_URI") or ""
    database = settings.storage.database or os.getenv("LACLAUGPT_MONGODB_DATABASE") or "laclaugpt"
    return MongoRetrievalBackend(uri=uri, database_name=database, project_id=settings.project_id)


def retrieve(
    settings: Any,
    *,
    text: str,
    title: str = "",
    sdk_session: SDKGraphRAGSession | None = None,
) -> RetrievalOutcome:
    """Return advisory graph context for one record, honouring the disabled/unavailable contract."""
    tools = settings.tools
    if not tools.graph_rag:
        return RetrievalOutcome(context=GraphContext(status="disabled", mode="none"))
    query = _query(text, title)
    if not query:
        return RetrievalOutcome(context=GraphContext(status="unavailable", mode="unavailable"))
    backend = getattr(tools, "graph_rag_backend", "mongo")
    if backend == "sqlite":
        return _sqlite_outcome(settings, query=query)
    if backend == "sdk":
        return _sdk_outcome(settings, query=query, session=sdk_session)
    try:
        backend_client = _backend(settings)
        context = backend_client.retrieve_context(
            query,
            filters={},
            top_k=tools.graph_rag_top_k,
            mode=tools.graph_rag_mode,
        )
    except Exception as exc:  # noqa: BLE001 - a tool failure must not become a silent empty context
        return RetrievalOutcome(
            context=GraphContext(
                status="unavailable",
                mode=tools.graph_rag_mode,
                detail=type(exc).__name__,
            )
        )
    return _context_outcome(context, mode=tools.graph_rag_mode, top_k=tools.graph_rag_top_k)
