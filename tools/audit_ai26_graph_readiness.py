"""Graph-readiness audit for the AI26 DNA/SNA layers (#578, #579).

The DNA export and the SNA export answer different questions and fail for different reasons, so they are
audited separately. The rule both share: **provisional coding is never reported as validated.** An export may
be generated from provisional relations — that is normal while a codebook is being applied — but calling the
result "validated" would turn a working product into a claim the review process has not made.

"SNA sources are absent" is reported as absent, with the four source counts at zero, rather than as an empty
graph that a reader might mistake for "no relations exist in the corpus".
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from typing import Any, Iterable, Mapping

__all__ = ["audit", "main"]


def _analysis(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """Analysis payloads are stored under `result.analysis`; accept a bare analysis mapping too."""
    if "result" in document and isinstance(document["result"], Mapping):
        return document["result"].get("analysis") or {}
    if "analysis" in document and isinstance(document["analysis"], Mapping):
        return document["analysis"]
    return document


def _items(analysis: Mapping[str, Any], key: str) -> list[Any]:
    value = analysis.get(key)
    return list(value) if isinstance(value, list) else []


def audit(documents: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    relations: list[Mapping[str, Any]] = []
    other: Counter[str] = Counter()
    sna_sources: Counter[str] = Counter()

    for document in documents:
        analysis = _analysis(document)
        relations.extend(
            item for item in _items(analysis, "relations") if isinstance(item, Mapping)
        )
        for key in ("equivalence_chains", "difference_chains", "antagonisms"):
            other[key] += len(_items(analysis, key))
        for key in ("actor_entity_relations", "relations_observed", "sna_relations", "stances"):
            sna_sources[key] += len(_items(analysis, key))

    review_status = Counter(str(item.get("review_status") or "UNREVIEWED") for item in relations)
    validated = review_status.get("VALIDATED", 0)
    provisional = review_status.get("PROVISIONAL", 0)

    if validated:
        dna_publishable = True
        dna_reason = f"{validated} validated relation(s) present"
    elif provisional:
        dna_publishable = False
        dna_reason = (
            f"{provisional} provisional relation(s) only — publishable as provisional coding, not as "
            "validated findings"
        )
    else:
        dna_publishable = False
        dna_reason = "no relation records with a review status"

    sna_total = sum(sna_sources.values())
    if sna_total:
        sna_publishable = True
        sna_reason = f"{sna_sources['actor_entity_relations']} observed actor–entity relation(s)"
    elif validated:
        # Relations exist but no SNA source fields: an inferred network drawn from them would be a
        # construction, not an observation, and must be labelled as such.
        sna_publishable = False
        sna_reason = (
            "no SNA sources present; any network would be inferred from relations, not observed"
        )
    else:
        sna_publishable = False
        sna_reason = "no SNA sources present and no validated relations to infer from"

    return {
        "dna": {
            "publishable": dna_publishable,
            "relation_records": len(relations),
            "review_status": dict(sorted(review_status.items())),
            "reason": dna_reason,
            "other_structures": {
                key: other[key]
                for key in ("equivalence_chains", "difference_chains", "antagonisms")
            },
        },
        "sna": {
            "publishable": sna_publishable,
            "sources": {
                key: sna_sources[key]
                for key in (
                    "actor_entity_relations",
                    "relations_observed",
                    "sna_relations",
                    "stances",
                )
            },
            "reason": sna_reason,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit AI26 graph readiness before exporting DNA/SNA"
    )
    parser.add_argument("documents", help="JSON file: a list of stored analysis documents")
    parser.add_argument("--json", action="store_true", help="print the report instead of a summary")
    args = parser.parse_args(argv)

    documents = json.loads(open(args.documents, encoding="utf-8").read())
    if isinstance(documents, Mapping):
        documents = [documents]
    report = audit(documents)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for layer in ("dna", "sna"):
            state = "PUBLISHABLE" if report[layer]["publishable"] else "NOT PUBLISHABLE"
            print(f"{layer}: {state} — {report[layer]['reason']}")
    return 0 if all(report[layer]["publishable"] for layer in ("dna", "sna")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
