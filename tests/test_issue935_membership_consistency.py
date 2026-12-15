"""Demand membership consistency (#925/#935 checklist item): disagreement is insufficient evidence.

The checklist requires a membership consistency check whose disagreements are flagged as insufficient
evidence and *never silently repaired*. These tests pin the three disagreement kinds and the clean case,
using synthetic records only.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.analysis.demand_roles import (
    ChainEvidence,
    DemandAssertion,
    DemandScope,
    EvidenceSpan,
    MembershipConflictKind,
    check_membership_consistency,
)

SPAN = EvidenceSpan(
    record_id="synthetic/1", locator="chars 0-40", quote="we ask the city to fund the clinic"
)


def _popular(demand_id: str, linked: list[str]) -> DemandAssertion:
    return DemandAssertion(
        demand_id=demand_id,
        label=f"demand {demand_id}",
        scope=DemandScope.POPULAR,
        scope_evidence=[SPAN],
        chain=ChainEvidence(
            linked_demand_ids=linked, links=["synthetic link citation"] * (len(linked) - 1)
        ),
        satisfaction_reason="no response recorded in the synthetic window",
    )


def _democratic(demand_id: str) -> DemandAssertion:
    return DemandAssertion(
        demand_id=demand_id,
        label=f"demand {demand_id}",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction_reason="no response recorded in the synthetic window",
    )


def test_consistent_reciprocal_chain_has_no_conflicts():
    a = _popular("a", ["a", "b"])
    b = _popular("b", ["a", "b"])
    report = check_membership_consistency([a, b])
    assert report.consistent is True
    assert report.conflicts == []
    assert report.verdict == "consistent"
    assert report.checked == 2


def test_a_scope_contradiction_is_reported_not_repaired():
    a = _popular("a", ["a", "b"])
    b = _democratic("b")
    report = check_membership_consistency([a, b])
    assert report.consistent is False
    assert report.verdict == "insufficient_evidence"
    kinds = {c.kind for c in report.conflicts}
    assert MembershipConflictKind.SCOPE_CONTRADICTION in kinds
    # The records are untouched: no scope was rewritten to make the set consistent.
    assert a.scope is DemandScope.POPULAR
    assert b.scope is DemandScope.DEMOCRATIC
    contradiction = next(
        c for c in report.conflicts if c.kind is MembershipConflictKind.SCOPE_CONTRADICTION
    )
    assert contradiction.verdict == "insufficient_evidence"
    assert set(contradiction.demand_ids) == {"a", "b"}
    assert "isolated democratic demand" in contradiction.reason


def test_an_asymmetric_link_is_flagged():
    a = _popular("a", ["a", "b"])
    b = _popular("b", ["b", "c"])
    c = _popular("c", ["b", "c"])
    report = check_membership_consistency([a, b, c])
    assert report.consistent is False
    asymmetric = [c for c in report.conflicts if c.kind is MembershipConflictKind.ASYMMETRIC_LINK]
    assert any(set(conflict.demand_ids) == {"a", "b"} for conflict in asymmetric)
    assert all(conflict.verdict == "insufficient_evidence" for conflict in report.conflicts)


def test_a_dangling_reference_is_reported():
    a = _popular("a", ["a", "ghost"])
    report = check_membership_consistency([a])
    assert report.consistent is False
    dangling = [c for c in report.conflicts if c.kind is MembershipConflictKind.DANGLING_REFERENCE]
    assert len(dangling) == 1
    assert "ghost" in dangling[0].reason


def test_undetermined_and_unlinked_demands_never_conflict():
    undetermined = DemandAssertion(
        demand_id="u",
        label="unclear demand",
        scope_reason="single mention, no addressee",
        satisfaction_reason="no response recorded in the synthetic window",
    )
    democratic = _democratic("d")
    report = check_membership_consistency([undetermined, democratic])
    assert report.consistent is True
    assert report.conflicts == []


def test_duplicate_ids_are_a_caller_error():
    with pytest.raises(ValueError, match="duplicate demand id"):
        check_membership_consistency([_democratic("x"), _democratic("x")])


def test_the_check_never_mutates_inputs():
    a = _popular("a", ["a", "b"])
    before = a.model_dump()
    check_membership_consistency([a, _democratic("b")])
    assert a.model_dump() == before
