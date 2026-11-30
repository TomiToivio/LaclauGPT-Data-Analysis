"""Refuse to call a graph layer publishable on provisional coding (#578, #579).

The dashboard's DNA/SNA views read derived structures: typed relations between entities, equivalence and
difference chains, antagonisms, and the observed actor relations behind the network layer. Those structures are
produced by coders, and a coder may leave a relation provisional. A layer that aggregates provisional rows and
then presents itself as a validated finding is the failure this audit exists to prevent: the graph looks like
evidence while its inputs are still review material.

Two rules, both conservative:

* **DNA** (the graph assembled from typed relations) is publishable only when at least one relation carries
  ``review_status = VALIDATED``. Counts of everything else — chains, antagonisms, provisional relations — are
  reported so an operator can see the shape without being able to mistake it for a validated layer.
* **SNA** (the actor network) is publishable only when something was *observed*: actor-entity relations,
  observed relations, SNA relations or stances. An inferred network from no observations is reported as absent
  rather than as an empty-but-fine network.

The audit takes documents, not a database handle, so it can run over an export, a fixture or a query result and
never needs write access. It is the same function used by ``tests/test_audit_ai26_graph_readiness.py``.

Usage::

    python tools/audit_ai26_graph_readiness.py records.jsonl [--json]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Mapping

__all__ = ["audit", "audit_documents"]

VALIDATED = "VALIDATED"

#: The analysis keys that make the network layer publishable, in the order a reader wants them.
SNA_SOURCES = ("actor_entity_relations", "relations_observed", "sna_relations", "stances")


def _analysis(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """The analysis section of a stored record, whichever shape it arrived in."""
    result = document.get("result")
    inner = result if isinstance(result, Mapping) else document
    analysis = inner.get("analysis")
    return analysis if isinstance(analysis, Mapping) else {}


def _rows(analysis: Mapping[str, Any], key: str) -> list[Any]:
    value = analysis.get(key)
    return list(value) if isinstance(value, (list, tuple)) else []


def _status_of(relation: Mapping[str, Any]) -> str:
    return str(relation.get("review_status") or "UNSPECIFIED").strip().upper() or "UNSPECIFIED"


def audit_documents(documents: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Count what the graph layers would be built from, and decide whether they may be published."""
    relations: list[Mapping[str, Any]] = []
    structures = {"equivalence_chains": 0, "difference_chains": 0, "antagonisms": 0}
    sna_counts = {key: 0 for key in SNA_SOURCES}

    for document in documents:
        analysis = _analysis(document)
        relations.extend(row for row in _rows(analysis, "relations") if isinstance(row, Mapping))
        structures["equivalence_chains"] += len(_rows(analysis, "equivalence_chains"))
        structures["difference_chains"] += len(_rows(analysis, "difference_chains"))
        structures["antagonisms"] += len(_rows(analysis, "antagonisms"))
        for key in SNA_SOURCES:
            sna_counts[key] += len(_rows(analysis, key))

    statuses = Counter(_status_of(relation) for relation in relations)
    validated = statuses.get(VALIDATED, 0)
    provisional = statuses.get("PROVISIONAL", 0)

    if validated:
        dna_reason = f"{validated} validated relation(s) back the layer; other statuses are reported as they are"
        dna_publishable = True
    elif provisional:
        dna_reason = (
            f"{provisional} provisional relation(s) and no validated one: the layer is review material, "
            "not a finding"
        )
        dna_publishable = False
    elif relations:
        dna_reason = "relations exist but none is validated; the layer is not publishable"
        dna_publishable = False
    else:
        dna_reason = "no typed relations are present; the layer has nothing to stand on"
        dna_publishable = False

    if any(sna_counts.values()):
        sna_reason = "observed actor material is present; the network may be drawn from it"
        sna_publishable = True
    else:
        sna_reason = (
            "no observed relations, stances or actor-entity links: any network would be inferred from "
            "identity or source lists"
        )
        sna_publishable = False

    return {
        "dna": {
            "publishable": dna_publishable,
            "relation_records": len(relations),
            "review_status": dict(sorted(statuses.items())),
            "reason": dna_reason,
            "other_structures": structures,
        },
        "sna": {
            "publishable": sna_publishable,
            "sources": sna_counts,
            "reason": sna_reason,
        },
    }


def audit(documents: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Alias kept for the audit's documented call shape."""
    return audit_documents(documents)


def _load(path: Path) -> list[Mapping[str, Any]]:
    documents: list[Mapping[str, Any]] = []
    if path.suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload if isinstance(payload, list) else [payload]
        return [row for row in rows if isinstance(row, Mapping)]
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if isinstance(row, Mapping):
                documents.append(row)
    return documents


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, help="JSONL or JSON of stored records")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args(argv)

    report = audit(_load(args.records))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    dna, sna = report["dna"], report["sna"]
    print(
        f"DNA layer: {'publishable' if dna['publishable'] else 'NOT publishable'} — {dna['reason']}"
    )
    print(
        f"  relations {dna['relation_records']}, statuses {dna['review_status']}, "
        f"structures {dna['other_structures']}"
    )
    print(
        f"SNA layer: {'publishable' if sna['publishable'] else 'NOT publishable'} — {sna['reason']}"
    )
    print(f"  sources {sna['sources']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
