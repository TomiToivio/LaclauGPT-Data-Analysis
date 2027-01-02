"""Synthetic regression tests for the additive demand contract."""

import pytest
from discourse_theory.step_1_discourse_theory import (
    Candidate,
    DemandClaim,
    DiscourseAnalysis,
    InputRecord,
    validate_analysis,
)
from pydantic import ValidationError


def candidate(**changes):
    data = dict(
        id="d1", label="Request", kind="demand", interpretation="A request", evidence_ids=["e1"]
    )
    data.update(changes)
    return Candidate.model_validate(data)


def claim(**changes):
    data = dict(scope="not_decidable", satisfaction="not_recorded", in_chain=False, addressee=None)
    data.update(changes)
    return DemandClaim.model_validate(data)


def test_legacy_and_explicit_unknown():
    assert candidate().demand_claim is None
    node = candidate(demand_claim=claim())
    restored = Candidate.model_validate_json(node.model_dump_json())
    assert restored.demand_claim.scope == "not_decidable"
    assert restored.demand_claim.satisfaction == "not_recorded"


def test_non_demand_cannot_carry_claim():
    with pytest.raises(ValidationError):
        candidate(kind="signifier", demand_claim=claim())


def test_satisfaction_independent_of_scope():
    node = candidate(demand_claim=claim(scope="democratic", satisfaction="refused"))
    assert node.demand_claim.scope == "democratic"


def test_chain_membership_disagreement():
    record = InputRecord.model_validate(
        {
            "source_id": "s1",
            "evidence": [
                {
                    "id": "e1",
                    "source_id": "s1",
                    "text": "Request",
                    "locator": "text",
                    "kind": "source_text",
                }
            ],
        }
    )
    result = DiscourseAnalysis.model_validate(
        {
            "source_id": "s1",
            "nodes": [candidate(demand_claim=claim(in_chain=True))],
            "relations": [],
            "signifier_roles": [],
            "populist_logic": {
                "verdict": "insufficient_evidence",
                "explanation": "Unknown",
                "evidence_ids": ["e1"],
                "people_id": None,
                "frontier_id": None,
                "demand_ids": [],
            },
            "hegemonic_candidate": None,
            "interpretation": "Request",
            "limitations": ["Synthetic fixture"],
        }
    )
    validate_analysis(record, result)
    assert result.populist_logic.verdict == "insufficient_evidence"
    assert "in_chain=True" in result.populist_logic.explanation
