"""Entity normalisation for Phase 2 (#802).

A model writes the same political entity in several shapes — "Perussuomalaiset",
"perussuomalaiset", "Perussuomalaiset " — and a graph built from that is a graph of spelling
variants. Normalisation here is deliberately narrow:

* it normalises the **label** (Unicode NFKC, case folding, whitespace, trailing punctuation);
* it merges nodes **only when the normalised label is identical within the same kind** — a demand
  and a signifier that happen to share a phrase stay separate things;
* it never merges on similarity, stemming or embeddings. Finnish compounds make fuzzy matching a
  generator of false identities, and a false identity is a corrupted research claim.

Every merge is recorded so the stored document can show what was folded together.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

KEY_VERSION = "label-v1"

_EDGE_PUNCT = " \t\n\r.,;:!?·•—–-–\"'”’)]}>»›…"
_LEAD_PUNCT = " \t\n\r(\"'“‘[<{«‹…"
_SPACE = re.compile(r"\s+")


def normalize_label(label: str) -> str:
    """Case-folded, punctuation-trimmed, whitespace-collapsed label. Diacritics are kept."""
    text = unicodedata.normalize("NFKC", str(label or ""))
    text = _SPACE.sub(" ", text).strip()
    text = text.strip(_EDGE_PUNCT).lstrip(_LEAD_PUNCT).strip()
    return text.casefold()


def node_key(kind: str, label: str) -> str:
    return f"{kind}\x1f{normalize_label(label)}"


@dataclass
class MergeRecord:
    into: str
    from_ids: list[str] = field(default_factory=list)
    kind: str = ""
    label: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "into": self.into,
            "from": list(self.from_ids),
            "kind": self.kind,
            "label": self.label,
        }


def merge_nodes(nodes: list[Any]) -> tuple[list[Any], dict[str, str], list[MergeRecord]]:
    """Collapse same-kind, same-label nodes into the first one; return the node list and mapping."""
    kept: list[Any] = []
    by_key: dict[str, Any] = {}
    mapping: dict[str, str] = {}
    merges: list[MergeRecord] = []

    for node in nodes:
        key = node_key(node.kind, node.label)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = node
            kept.append(node)
            mapping[node.id] = node.id
            continue
        existing.evidence_ids = sorted({*existing.evidence_ids, *node.evidence_ids})
        mapping[node.id] = existing.id
        record = next((m for m in merges if m.into == existing.id), None)
        if record is None:
            merges.append(
                MergeRecord(
                    into=existing.id, from_ids=[node.id], kind=node.kind, label=existing.label
                )
            )
        else:
            record.from_ids.append(node.id)

    return kept, mapping, merges


def remap_analysis(result: Any) -> tuple[Any, list[MergeRecord]]:
    """Apply the merge to relations, signifier roles and the populist logic, in place on a copy."""
    nodes, mapping, merges = merge_nodes(list(result.nodes))
    merged = result.model_copy(deep=True)
    merged.nodes = nodes
    merged.relations = [
        edge.model_copy(update={"source": mapping[edge.source], "target": mapping[edge.target]})
        for edge in merged.relations
    ]
    # A relation a merge turned into a self-loop carried no relational claim to begin with.
    merged.relations = [edge for edge in merged.relations if edge.source != edge.target]
    merged.signifier_roles = [
        role.model_copy(update={"node_id": mapping[role.node_id]})
        for role in merged.signifier_roles
    ]
    seen: set[str] = set()
    unique_roles = []
    for role in merged.signifier_roles:
        marker = f"{role.node_id}\x1f{role.role}"
        if marker in seen:
            continue
        seen.add(marker)
        unique_roles.append(role)
    merged.signifier_roles = unique_roles

    logic = merged.populist_logic
    merged.populist_logic = logic.model_copy(
        update={
            "people_id": mapping.get(logic.people_id, logic.people_id) if logic.people_id else None,
            "frontier_id": mapping.get(logic.frontier_id, logic.frontier_id)
            if logic.frontier_id
            else None,
            "demand_ids": sorted({mapping.get(d, d) for d in logic.demand_ids if d}),
        }
    )
    if merged.hegemonic_candidate:
        merged.hegemonic_candidate = mapping.get(
            merged.hegemonic_candidate, merged.hegemonic_candidate
        )
    return merged, merges
