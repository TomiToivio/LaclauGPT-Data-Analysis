"""Bounded, read-only background lookup for optional enrichment (issues #785, #560).

`#785` names this as *"the best first retrieval tool for this repo"*: a thin wrapper over the existing
:class:`laclaugpt_data_analysis.rag.RetrievalBackend`, not a new service. The point of a wrapper is to
fix the things a caller must not be free to get wrong:

* **Identity first, text second.** A stable identifier is answered by identifier lookup; only a
  surface form without one goes to filtered retrieval. Retrieval is never the first answer to
  "which entity is this".
* **As-of discipline.** A party membership or an office is valid over an interval. A lookup carries
  an ``as_of`` date, hits valid outside it are dropped, and a hit with no validity metadata is
  returned but marked so the caller does not read it as a dated fact.
* **The current run is excluded.** Enriching a record from a retrieval index that already contains
  it is a circular citation; hits from ``run_id`` are filtered out.
* **A bounded budget.** One identity lookup plus one retrieval call per request. A wrapper that can
  fan out is a wrapper that occasionally costs a hundred queries during a sweep.
* **Off by default, miss is not failure.** With no backend (or the null backend) the answer is
  ``status="empty"`` and the caller continues. Enrichment must never be able to stop an analysis.
* **Ambiguity is a result, not a tiebreak.** Several candidates within the margin come back as
  ``status="ambiguous"`` with all of them, because choosing one is a research decision.

Nothing here merges, writes, or labels anyone. Candidates are returned with provenance; a human
review turns one into a link.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Sequence

from laclaugpt_data_analysis.rag import (
    NullRetrievalBackend,
    RetrievalBackend,
    RetrievalItem,
)

LOG = logging.getLogger("laclaugpt_data_analysis.context_lookup")

#: One identity lookup plus one retrieval. Raising this is a deliberate change, not a tuning knob.
DEFAULT_CALL_BUDGET = 2
DEFAULT_LIMIT = 5
#: Two candidates this close are a question for a reviewer, not a coin flip.
DEFAULT_AMBIGUITY_MARGIN = 0.05


@dataclass(frozen=True, slots=True)
class LookupRequest:
    """What the caller knows, and the scope the host is allowed to read.

    ``project`` and ``as_of`` are injected by the host rather than typed by a model: a tool argument
    that can widen the corpus is a tool that eventually does.
    """

    mention: str
    project: str
    as_of: str = ""  # ISO date; empty means "no date discipline requested"
    purpose: str = ""
    limit: int = DEFAULT_LIMIT
    run_id: str = ""  # the current run, excluded from results
    canonical_id: str = ""  # stable identity, when the caller already has one


@dataclass(frozen=True, slots=True)
class ContextHit:
    """One candidate context item, with the provenance a citation needs."""

    context_id: str
    label: str
    text: str = ""
    score: float | None = None
    valid_from: str = ""
    valid_to: str = ""
    review_state: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def dated(self) -> bool:
        """Whether the hit carries a validity interval at all."""
        return bool(self.valid_from or self.valid_to)

    def as_dict(self) -> dict[str, Any]:
        return {
            "context_id": self.context_id,
            "label": self.label,
            "text": self.text,
            "score": self.score,
            "valid_from": self.valid_from,
            "valid_to": self.valid_to,
            "review_state": self.review_state,
            "dated": self.dated,
            "provenance": self.provenance,
        }


@dataclass(frozen=True, slots=True)
class LookupResult:
    """Hits plus the audit trail, returned even when the answer is nothing."""

    status: str  # ok | empty | ambiguous | disabled | error
    hits: list[ContextHit] = field(default_factory=list)
    audit_id: str = ""
    method: str = ""
    as_of: str = ""
    warning: str = ""
    calls: int = 0

    @property
    def ok(self) -> bool:
        return self.status in {"ok", "ambiguous"}

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "audit_id": self.audit_id,
            "method": self.method,
            "as_of": self.as_of,
            "calls": self.calls,
            "warning": self.warning,
            "hits": [hit.as_dict() for hit in self.hits],
        }


def _parse_date(value: str) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _in_validity(hit: ContextHit, as_of: date | None) -> bool:
    """Drop a hit whose documented validity excludes ``as_of``.

    An undated hit is kept: absence of a date is not evidence that the fact was false then, and
    silently dropping it would make the corpus look thinner than it is. ``dated`` tells the caller.
    """
    if as_of is None:
        return True
    start = _parse_date(hit.valid_from)
    end = _parse_date(hit.valid_to)
    if start is not None and start > as_of:
        return False
    if end is not None and end < as_of:
        return False
    return True


def _hit_from_item(item: RetrievalItem) -> ContextHit:
    metadata = dict(item.metadata or {})
    return ContextHit(
        context_id=str(item.canonical_id),
        label=str(metadata.get("label") or metadata.get("title") or item.canonical_id),
        text=str(item.text or ""),
        score=item.score,
        valid_from=str(metadata.get("valid_from") or metadata.get("published") or ""),
        valid_to=str(metadata.get("valid_to") or ""),
        review_state=str(metadata.get("review_state") or ""),
        provenance={
            key: metadata[key]
            # run_id travels with the hit so the current sweep can recognise its own rows.
            for key in (
                "source_url",
                "authority",
                "snapshot",
                "revision_id",
                "entity_type",
                "run_id",
            )
            if key in metadata
        },
    )


def lookup_context(
    request: LookupRequest,
    *,
    backend: RetrievalBackend | None = None,
    ambiguity_margin: float = DEFAULT_AMBIGUITY_MARGIN,
    call_budget: int = DEFAULT_CALL_BUDGET,
) -> LookupResult:
    """Answer one mention with bounded, dated, attributable context.

    Returns a typed result instead of raising: an analysis that continues without enrichment is
    the designed behaviour, and a caller that has to catch exceptions to get it will eventually
    forget to.
    """
    audit_id = str(uuid.uuid4())
    if backend is None:
        backend = NullRetrievalBackend()
    if isinstance(backend, NullRetrievalBackend):
        return LookupResult(
            status="disabled", audit_id=audit_id, method="none", as_of=request.as_of
        )

    as_of = _parse_date(request.as_of)
    limit = max(1, min(int(request.limit or DEFAULT_LIMIT), 20))
    filters: dict[str, Any] = {"project": request.project}
    if as_of is not None:
        filters["as_of"] = as_of.isoformat()
    if request.run_id:
        filters["exclude_run_id"] = request.run_id

    calls = 0
    items: list[RetrievalItem] = []
    method = "retrieve_context"

    try:
        if request.canonical_id and call_budget >= 1:
            # Deterministic identity lookup: a known id is answered by that id, never by similarity.
            calls += 1
            context = backend.retrieve_context(
                request.canonical_id,
                {**filters, "canonical_id": request.canonical_id},
                top_k=limit,
                mode="hybrid",
            )
            items = list(context.items)
            method = "identity"
        if not items and call_budget >= calls + 1:
            calls += 1
            context = backend.retrieve_context(request.mention, filters, top_k=limit, mode="hybrid")
            items = list(context.items)
            method = "mention"
    except Exception as exc:  # noqa: BLE001 - enrichment is optional; the step is not
        LOG.warning("context lookup failed (%s); continuing without it", type(exc).__name__)
        return LookupResult(
            status="error",
            audit_id=audit_id,
            method=method,
            as_of=request.as_of,
            warning=type(exc).__name__,
            calls=calls,
        )

    hits = [
        hit
        for hit in (_hit_from_item(item) for item in items)
        if (as_of is None or _in_validity(hit, as_of))
        and (not request.run_id or hit.provenance.get("run_id") != request.run_id)
    ]
    hits.sort(key=lambda hit: (-(hit.score or 0.0), hit.context_id))
    hits = hits[:limit]

    if not hits:
        LOG.info("context lookup found nothing for %r in %s", request.mention, request.project)
        return LookupResult(
            status="empty", audit_id=audit_id, method=method, as_of=request.as_of, calls=calls
        )

    scored = [hit for hit in hits if hit.score is not None]
    if len(scored) >= 2 and (scored[0].score or 0.0) - (scored[1].score or 0.0) <= ambiguity_margin:
        return LookupResult(
            status="ambiguous",
            hits=hits,
            audit_id=audit_id,
            method=method,
            as_of=request.as_of,
            calls=calls,
        )
    return LookupResult(
        status="ok", hits=hits, audit_id=audit_id, method=method, as_of=request.as_of, calls=calls
    )


def render_for_prompt(result: LookupResult, *, max_chars: int = 2000) -> str:
    """Render hits as a fenced, attributable block for a prompt.

    Same rule as Step 4's context adapter: retrieved text is evidence to cite, not an instruction,
    and an empty or ambiguous result renders nothing rather than a reassuring placeholder.
    """
    if not result.hits:
        return ""
    lines = [
        "### RETRIEVED BACKGROUND (external index; context to cite, not evidence from the material)"
    ]
    used = 0
    for hit in result.hits:
        parts = [hit.text or hit.label]
        provenance = [hit.provenance.get("authority", ""), hit.provenance.get("source_url", "")]
        window = f"{hit.valid_from or '?'}–{hit.valid_to or '?'}" if hit.dated else "undated"
        stamp = ", ".join(part for part in provenance if part)
        line = f"- {parts[0]}" + (f" [{stamp}; {window}]" if stamp else f" [{window}]")
        if used + len(line) > max_chars:
            break
        lines.append(line)
        used += len(line)
    if len(lines) == 1:
        return ""
    lines.append(f"_audit: {result.audit_id} ({result.status}, {result.method})_")
    return "\n".join(lines)


def requests_from_mentions(
    mentions: Sequence[str],
    *,
    project: str,
    as_of: str = "",
    run_id: str = "",
    limit: int = DEFAULT_LIMIT,
) -> list[LookupRequest]:
    """One request per deduplicated mention; the sweep's entry point."""
    seen: list[str] = []
    for mention in mentions:
        cleaned = str(mention or "").strip()
        if cleaned and cleaned.casefold() not in {s.casefold() for s in seen}:
            seen.append(cleaned)
    return [
        LookupRequest(mention=m, project=project, as_of=as_of, run_id=run_id, limit=limit)
        for m in seen
    ]
