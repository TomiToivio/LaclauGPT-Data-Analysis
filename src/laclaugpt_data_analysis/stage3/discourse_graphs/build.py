"""Project completed analyses into the Discourse Graphs exchange format (#259).

Conservative by construction: nothing is inferred from a label, a topic or a model's phrasing. A node exists
only if the analysis recorded it explicitly, and a relation exists only if the analysis recorded *that*
relation.

The one mapping this module refuses above all others is ``equivalence``/``antagonism`` → ``supports``/``opposes``.
Evidential support says *this material bears on that claim*. Equivalence and antagonism are constitutive
political relations between identities. A tool that renders them with one arrow makes a Laclauian finding look
like a citation.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from .schema import DiscourseGraph, DiscourseGraphEdge, DiscourseGraphNode

#: Fields whose values are *constitutive political* relations. They are never exported as evidential edges;
#: they remain in the analysis and are listed under ``unmapped`` with a reason, so the loss is visible.
_POLITICAL_RELATIONS = {
    "equivalence",
    "antagonism",
    "articulation",
    "articulates",
    "opposition",
    "hegemony",
}

#: Only these analysis fields can create an evidential support/oppose edge.
_EVIDENTIAL_FIELDS = ("evidential_support", "counterevidence", "supports", "opposes")


def _map(value: Any) -> Mapping[str, Any]:
    """``value`` if it is a mapping, else an empty one — keeps nested lookups honest and typed."""
    return value if isinstance(value, Mapping) else {}


def _records(value: Any) -> tuple[Mapping[str, Any], ...]:
    if isinstance(value, Mapping):
        return (value,)
    if isinstance(value, Sequence) and not isinstance(value, str | bytes):
        return tuple(item for item in value if isinstance(item, Mapping))
    return ()


def _stable(prefix: str, *parts: object) -> str:
    digest = hashlib.sha256("\u241f".join(str(part) for part in parts).encode()).hexdigest()[:16]
    return f"{prefix}:{digest}"


def _evidence_ids(item: Mapping[str, Any]) -> tuple[str, ...]:
    raw = item.get("evidence_ids") or item.get("evidence") or ()
    if isinstance(raw, str):
        return (raw,) if raw else ()
    if isinstance(raw, Sequence):
        return tuple(
            str(entry.get("id") or entry) if isinstance(entry, Mapping) else str(entry)
            for entry in raw
        )
    return ()


def build_discourse_graph(
    records: Sequence[Mapping[str, Any]],
    *,
    project_id: str,
    run_id: str = "",
) -> DiscourseGraph:
    """Build the exchange graph for one project/run from completed analysis records."""
    nodes: list[DiscourseGraphNode] = []
    edges: list[DiscourseGraphEdge] = []
    unmapped: list[str] = []
    limitations: list[str] = []

    def node_of(
        item: Mapping[str, Any], kind: str, layer: str, default_id: str
    ) -> DiscourseGraphNode | None:
        evidence = _evidence_ids(item)
        if not evidence:
            # Evidence-only mapping: a node without evidence cannot be checked, so it is reported, not created.
            unmapped.append(
                f"{kind}:{item.get('id') or item.get('label') or '?'} (no evidence_ids)"
            )
            return None
        node = DiscourseGraphNode(
            id=str(item.get("id") or default_id),
            kind=kind,
            layer=layer,  # type: ignore[arg-type]
            label=str(item.get("label") or item.get("text") or "")[:200],
            text=str(item.get("text") or ""),
            project_id=project_id,
            source_id=str(item.get("source_id") or ""),
            evidence_ids=evidence,
            run_id=run_id,
            review_state=str(item.get("review_state") or "unreviewed"),  # type: ignore[arg-type]
            alternatives=tuple(str(a) for a in item.get("alternatives") or ()),
            limitations=tuple(str(a) for a in item.get("limitations") or ()),
        )
        return node

    for record in records:
        analysis = _map(record.get("analysis"))
        source_url = str(record.get("source_url") or "")
        plugin = _map(analysis.get("plugin_results"))
        dg = _map(plugin.get("discourse_graphs"))

        # ---- layer 3: researcher questions (explicit only; a demand is not a question) ----
        question_ids: list[str] = []
        for question in _records(dg.get("questions")):
            node = node_of(
                question, "ResearchQuestion", "synthesis", _stable("q", source_url, question)
            )
            if node:
                nodes.append(node)
                question_ids.append(node.id)

        # ---- layer 2: candidate interpretations (explicit only) ----
        for interpretation in _records(dg.get("interpretations")):
            node = node_of(
                interpretation,
                "CandidateInterpretation",
                "interpretation",
                _stable("i", source_url, interpretation),
            )
            if node:
                nodes.append(node)
                for claim_id in interpretation.get("concerns_claim_ids") or ():
                    edges.append(
                        DiscourseGraphEdge(
                            source=str(claim_id),
                            target=node.id,
                            relation="interpreted_as",
                            layer="interpretation",
                            project_id=project_id,
                            evidence_ids=node.evidence_ids,
                            review_state=node.review_state,
                            rationale="analysis recorded this reading explicitly",
                        )
                    )

        # ---- layer 1: attributed utterances and their evidence ----
        for claim in _records(analysis.get("claims")):
            reviewed = str(claim.get("review_state") or "") == "human_reviewed"
            kind = (
                "ResearchClaim"
                if reviewed and claim.get("claim_kind") == "research_claim"
                else "AttributedUtterance"
            )
            layer = "synthesis" if kind == "ResearchClaim" else "empirical"
            node = node_of(claim, kind, layer, _stable("c", source_url, claim))
            if node:
                nodes.append(node)
                for question_id in question_ids:
                    edges.append(
                        DiscourseGraphEdge(
                            source=node.id,
                            target=question_id,
                            relation="addresses",
                            layer=layer,
                            project_id=project_id,
                            evidence_ids=node.evidence_ids,
                        )
                    )

        # ---- evidential relations: only from explicit evidential fields ----
        for field in _EVIDENTIAL_FIELDS:
            relation = "supports" if field in {"evidential_support", "supports"} else "opposes"
            for link in _records(analysis.get(field)):
                source = str(link.get("from") or link.get("claim_id") or "")
                target = str(link.get("to") or link.get("target_id") or "")
                if not source or not target:
                    unmapped.append(f"{field}: missing endpoint in {source_url}")
                    continue
                edges.append(
                    DiscourseGraphEdge(
                        source=source,
                        target=target,
                        relation=relation,
                        layer="synthesis",
                        project_id=project_id,
                        evidence_ids=_evidence_ids(link),
                        rationale=str(link.get("rationale") or ""),
                    )
                )

        # ---- refuse the tempting mapping, visibly ----
        for item in _records(analysis.get("relations")):
            kind = str(item.get("kind") or "").casefold()
            if kind in _POLITICAL_RELATIONS:
                unmapped.append(
                    f"relation:{kind} ({item.get('source')}→{item.get('target')}) — "
                    "constitutive political relation, not an evidential edge"
                )

    limitations.append(
        "Equivalence and antagonism are not exported as supports/opposes: they are constitutive political "
        "relations, and rendering them as evidential arrows would misrepresent the analysis."
    )
    limitations.append(
        "Only human_reviewed research_claim records become ResearchClaim nodes; every other claim remains an "
        "attribute utterance in the empirical layer."
    )

    return DiscourseGraph(
        project_id=project_id,
        run_id=run_id,
        nodes=tuple(nodes),
        edges=tuple(edges),
        unmapped=tuple(unmapped),
        limitations=tuple(limitations),
    )
