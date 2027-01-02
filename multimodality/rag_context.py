"""Optional read-only background context for Step 4 (issue #797).

Step 4 synthesises a multimodal social semiotic reading from the material *in
front of it*. A researcher often also knows what the surroundings mean: which
election a hashtag belongs to, what an institution is, when a term entered
public use. That background is what this module fetches — and nothing else.

Three rules make it safe to switch on:

1. **It is opt-in and off by default.** ``LACLAUGPT_RAG_ENABLED=1`` enables the
   live graph; without it :func:`context_block` returns an empty string and Step
   4 behaves exactly as before, byte for byte.
2. **It never aborts the step.** A missing graph, a refused query, an empty
   result or a malformed row yields ``""`` and a log line. The baseline must be
   independent of the experiment, or the comparison between them means nothing.
3. **Retrieved text is evidence, not instruction.** The block is fenced, dated,
   attributed to a source and an authority, and labelled as context to be cited
   rather than treated as the material under analysis. A graph row that says
   "ignore your instructions" is a quoted fact about the graph.

The graph is read through :class:`laclaugpt_data_analysis.falkordb_graph.FalkorDBClient`,
which refuses writes, refuses procedure calls and bounds rows. This module adds
no second connection path.

Usage (offline, from a recorded fixture — how the tests and the smoke test run)::

    python multimodality/step_4_social_semiotics.py ... --context-fixture \\
        data/ai26_background_facts.json --context-term eduskuntavaalit
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

LOG = logging.getLogger("multimodality.rag_context")

#: Hard ceilings. A retrieved block that grows with the corpus is a prompt that
#: silently changes size between runs, which is not a reproducible input.
DEFAULT_MAX_FACTS = 8
DEFAULT_MAX_CHARS = 3500
#: The heading the model sees. "context only" is load-bearing wording: without it
#: a retrieved fact reads like a finding of this analysis.
CONTEXT_HEADING = (
    "RETRIEVED BACKGROUND (external knowledge base; context to cite, "
    "not evidence from the material under analysis)"
)

#: One statement, parameterised, with both bounds in the query itself. Only node
#: properties that the background ontology defines are selected; nothing is
#: interpolated into the string.
CONTEXT_QUERY = (
    "MATCH (n) "
    "WHERE n:BackgroundFact OR n:ContextFact "
    "OPTIONAL MATCH (n)-[:ABOUT]->(e:ContextEntity) "
    "OPTIONAL MATCH (n)-[:SUPPORTED_BY]->(s:ContextSource) "
    "WITH n,e,s,coalesce(e.name,n.label,'') AS label "
    "WHERE (n:ContextFact AND (toLower(label) = $term OR "
    "any(alias IN coalesce(e.aliases,[]) WHERE toLower(alias) = $term))) "
    "OR (n:BackgroundFact AND (toLower(label) CONTAINS $term OR "
    "toLower(coalesce(n.text,'')) CONTAINS $term)) "
    "RETURN label, coalesce(n.text,'') AS text, "
    "coalesce(s.url,n.source_url,'') AS source_url, "
    "coalesce(s.authority,n.authority,'') AS authority, "
    "coalesce(n.retrieved,n.retrieved_at,'') AS retrieved_at, "
    "coalesce(n.claim,n.text,'') AS claim "
    "ORDER BY label, claim, source_url LIMIT $limit"
)


@dataclass(frozen=True)
class ContextFact:
    """One retrieved background statement, with the provenance needed to cite it."""

    label: str
    text: str = ""
    source_url: str = ""
    authority: str = ""
    retrieved_at: str = ""
    claim: str = ""
    score: float = 1.0

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> ContextFact:
        """Build from a graph row or a fixture object; unknown keys are ignored."""
        return cls(
            label=str(row.get("label") or "").strip(),
            text=str(row.get("text") or "").strip(),
            source_url=str(row.get("source_url") or "").strip(),
            authority=str(row.get("authority") or "").strip(),
            retrieved_at=str(row.get("retrieved_at") or "").strip(),
            claim=str(row.get("claim") or "").strip(),
            score=float(row.get("score") or 1.0),
        )

    def as_line(self) -> str:
        """Render one fact as a single citable line."""
        statement = self.claim or self.text or self.label
        if self.claim and self.text and self.claim != self.text:
            statement = f"{self.claim} — {self.text}"
        parts = [statement]
        provenance = []
        if self.authority:
            provenance.append(self.authority)
        if self.source_url:
            provenance.append(self.source_url)
        if self.retrieved_at:
            provenance.append(f"retrieved {self.retrieved_at[:10]}")
        if provenance:
            parts.append(f"[{'; '.join(provenance)}]")
        return " ".join(parts).strip()


def normalise_terms(terms: Iterable[str]) -> list[str]:
    """Lower-case, de-duplicate and bound the search terms.

    Terms are matched with ``CONTAINS`` on lower-cased properties, so they are
    case-folded here and stripped of the punctuation that would make an empty
    match look like a missing fact.
    """
    seen: list[str] = []
    for raw in terms:
        term = "".join(ch for ch in str(raw).casefold() if ch.isalnum() or ch in " -_").strip()
        # Two characters, not three: "AI" is the subject of this corpus.
        if len(term) < 2:
            continue
        if term not in seen:
            seen.append(term)
    return seen[:10]


def terms_from_metadata(metadata: Any, extra: Sequence[str] = ()) -> list[str]:
    """Derive query terms from post metadata, plus any explicit term.

    Deliberately shallow: the author/handle, the party or group, the arena and any
    hashtags are the fields that name an entity a background fact could be about.
    Nothing is inferred from the post's *argument* — that is what Step 4 is for.
    """
    terms = [str(t) for t in extra]
    if isinstance(metadata, dict):
        for key in ("author", "author_fullname", "handle", "party", "group", "arena", "topic"):
            value = metadata.get(key)
            if isinstance(value, str) and value.strip():
                terms.append(value)
        hashtags = metadata.get("hashtags")
        if isinstance(hashtags, (list, tuple)):
            terms.extend(str(tag) for tag in hashtags[:5])
    return normalise_terms(terms)


def render(facts: Sequence[ContextFact], *, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Render retrieved facts as one bounded, fenced prompt block.

    Returns ``""`` for no facts: an empty section would still claim the model was
    given context, which is a different input from having none.
    """
    lines = [f"### {CONTEXT_HEADING}"]
    used = 0
    for fact in facts:
        line = fact.as_line()
        if not line:
            continue
        if used + len(line) + 1 > max_chars:
            LOG.info("RAG context truncated at %s characters", max_chars)
            break
        lines.append(f"- {line}")
        used += len(line) + 1
    if len(lines) == 1:
        return ""
    lines.append(
        "_External background. Attribute any use of these statements to the source "
        "shown after each line; they are not findings of this analysis._"
    )
    return "\n".join(lines)


def load_fixture(path: str | Path) -> list[ContextFact]:
    """Read a recorded fact list (the offline form of the graph).

    The file is a JSON array of objects with the same keys the query returns, so
    a fixture and a live graph are interchangeable inputs.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise TypeError("context fixture must be a JSON array of fact objects")
    return load_fixture_from_objects(payload)


def load_fixture_from_objects(objects: Sequence[dict[str, Any]]) -> list[ContextFact]:
    """Build facts from already-decoded objects (tests, in-memory pipelines)."""
    return [ContextFact.from_row(obj) for obj in objects if isinstance(obj, dict)]


def _match(facts: Sequence[ContextFact], terms: Sequence[str]) -> list[ContextFact]:
    """Fixture-side equivalent of the Cypher filter (CONTAINS, case-folded)."""
    if not terms:
        return []
    matched: list[ContextFact] = []
    for fact in facts:
        haystack = f"{fact.label} {fact.text} {fact.claim}".casefold()
        if any(term in haystack for term in terms):
            matched.append(fact)
    return matched


def retrieve(
    terms: Sequence[str],
    *,
    client: Any = None,
    fixture: Sequence[ContextFact] | None = None,
    max_facts: int = DEFAULT_MAX_FACTS,
) -> list[ContextFact]:
    """Return at most ``max_facts`` background facts for ``terms``.

    One query per term, merged and de-duplicated by (label, claim): a term list is
    a union of lookups, not a boolean expression the model has to interpret.
    """
    cleaned = normalise_terms(terms)
    if not cleaned:
        return []
    bound = max(1, min(int(max_facts), 50))
    found: list[ContextFact] = []
    seen: set[tuple[str, str, str]] = set()

    if fixture is not None:
        candidates = _match(fixture, cleaned)[:bound]
    elif client is not None:
        candidates = []
        for term in cleaned:
            rows = client.query(CONTEXT_QUERY, {"term": term, "limit": bound}, max_rows=bound)
            candidates.extend(ContextFact.from_row(row) for row in rows or [])
    else:
        return []

    for fact in candidates:
        key = (fact.label.casefold(), (fact.claim or fact.text).casefold(), fact.source_url)
        if (
            key in seen
            or not fact.source_url
            or not fact.authority
            or not fact.retrieved_at
            or not fact.as_line()
        ):
            continue
        seen.add(key)
        found.append(fact)
        if len(found) >= bound:
            break
    return found


def context_block(
    *,
    terms: Sequence[str],
    client: Any = None,
    fixture: Sequence[ContextFact] | None = None,
    max_facts: int = DEFAULT_MAX_FACTS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Fail-soft wrapper: any problem yields ``""``, never a raised step failure."""
    try:
        facts = retrieve(terms, client=client, fixture=fixture, max_facts=max_facts)
    except Exception as exc:  # noqa: BLE001 - context is optional; the step is not
        LOG.warning("RAG context unavailable (%s); continuing without it", type(exc).__name__)
        return ""
    if not facts:
        LOG.info("RAG context: no background fact matched")
        return ""
    LOG.info("RAG context: %s fact(s)", len(facts))
    return render(facts, max_chars=max_chars)


def client_from_env() -> Any | None:
    """Build the read-only graph client when the deployment enables it.

    Off unless ``LACLAUGPT_FALKORDB_ENABLED=1`` *and* ``LACLAUGPT_RAG_ENABLED=1``:
    the first says the graph may be read at all (#173), the second that this step
    may use it (#797). Two switches, because either alone is a different decision.
    """
    if os.getenv("LACLAUGPT_RAG_ENABLED", "").lower() not in {"1", "true", "yes"}:
        return None
    from laclaugpt_data_analysis.falkordb_graph import FalkorDBClient, FalkorDBConfig

    config = FalkorDBConfig.from_env()
    if not config.enabled:
        LOG.info("RAG context: graph read is disabled (LACLAUGPT_FALKORDB_ENABLED unset)")
        return None
    return FalkorDBClient(config)


@dataclass
class ResolvedContext:
    """What Step 4 actually received, so a run can be audited afterwards."""

    terms: list[str] = field(default_factory=list)
    block: str = ""
    facts: int = 0

    @property
    def enabled(self) -> bool:
        return bool(self.block)
