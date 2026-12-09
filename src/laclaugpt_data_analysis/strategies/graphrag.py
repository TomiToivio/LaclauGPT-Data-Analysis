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
from typing import Any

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


def _backend(settings: Any) -> Any:
    """Build the project-scoped backend, importing it lazily so a disabled tool costs nothing."""
    from ..mongodb_rag import MongoRetrievalBackend

    uri = os.getenv("LACLAUGPT_MONGODB_URI") or os.getenv("LACLAUGPT_MONGO_URI") or ""
    database = settings.storage.database or os.getenv("LACLAUGPT_MONGODB_DATABASE") or "laclaugpt"
    return MongoRetrievalBackend(uri=uri, database_name=database, project_id=settings.project_id)


def retrieve(settings: Any, *, text: str, title: str = "") -> RetrievalOutcome:
    """Return advisory graph context for one record, honouring the disabled/unavailable contract."""
    tools = settings.tools
    if not tools.graph_rag:
        return RetrievalOutcome(context=GraphContext(status="disabled", mode="none"))
    try:
        backend = _backend(settings)
        query = _query(text, title)
        if not query:
            return RetrievalOutcome(context=GraphContext(status="unavailable", mode="unavailable"))
        context = backend.retrieve_context(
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
    audit = context.audit
    status = "ok" if audit.status == "ok" else "unavailable"
    return RetrievalOutcome(
        context=GraphContext(
            status=status,
            mode=str(audit.method or tools.graph_rag_mode),
            hits=list(audit.selected_canonical_ids)[: tools.graph_rag_top_k],
            detail=str(audit.warning or "") if status == "unavailable" else "",
        ),
        rendered=context.render(max_chars=6_000),
    )
