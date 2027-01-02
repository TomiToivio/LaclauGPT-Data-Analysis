"""The graph-readiness audit must refuse to call provisional coding validated (#578, #579)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from audit_ai26_graph_readiness import audit  # noqa: E402  (path set above)


def _doc(relations=None, **analysis):
    payload = {"result": {"analysis": {"relations": relations or [], **analysis}}}
    return payload


def test_provisional_relations_block_the_dna_layer() -> None:
    report = audit([_doc([{"relation_type": "identity", "review_status": "PROVISIONAL"}] * 3)])
    assert report["dna"]["publishable"] is False
    assert report["dna"]["relation_records"] == 3
    assert report["dna"]["review_status"] == {"PROVISIONAL": 3}
    assert "provisional" in report["dna"]["reason"]


def test_one_validated_relation_makes_the_layer_publishable() -> None:
    report = audit([_doc([{"relation_type": "identity", "review_status": "VALIDATED"}])])
    assert report["dna"]["publishable"] is True
    assert "validated relation" in report["dna"]["reason"]


def test_absent_sna_sources_are_reported_as_absent_not_as_empty() -> None:
    report = audit([_doc(relations=[{"review_status": "VALIDATED"}])])
    assert report["sna"]["publishable"] is False
    assert report["sna"]["sources"] == {
        "actor_entity_relations": 0,
        "relations_observed": 0,
        "sna_relations": 0,
        "stances": 0,
    }
    assert "inferred" in report["sna"]["reason"]


def test_observed_relations_make_sna_possible() -> None:
    report = audit([_doc(relations=[], actor_entity_relations=[{"source": "a", "target": "b"}])])
    assert report["sna"]["publishable"] is True


def test_the_audit_counts_structures_without_treating_them_as_validated() -> None:
    report = audit([_doc(relations=[], equivalence_chains=[{"id": 1}], antagonisms=[{"id": 2}])])
    assert report["dna"]["other_structures"] == {
        "equivalence_chains": 1,
        "difference_chains": 0,
        "antagonisms": 1,
    }
    assert report["dna"]["publishable"] is False
