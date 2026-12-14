"""Demand scope and satisfaction (#925, #935): the cases the theory requires, on synthetic input.

Each test pins a rule the issues name explicitly, because the attractive wrong inference is always the same:
treating co-occurrence as articulation, or silence as dissatisfaction.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.analysis.demand_roles import (
    ChainEvidence,
    DemandAssertion,
    DemandScope,
    EvidenceSpan,
    Satisfaction,
    SatisfactionSource,
)

SPAN = EvidenceSpan(
    record_id="synthetic/1", locator="chars 0-40", quote="we ask the city to fund the clinic"
)


def test_an_isolated_request_is_a_democratic_demand_even_if_it_is_unmet():
    demand = DemandAssertion(
        demand_id="d1",
        label="fund the clinic",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.REFUSED,
        satisfaction_source=SatisfactionSource.OBSERVED,
        satisfaction_evidence=[SPAN],
    )
    assert demand.established
    # The theory's point: unmet and isolated is still democratic, so a refusal does not promote it.
    assert demand.scope is DemandScope.DEMOCRATIC


def test_a_chain_of_two_cited_demands_supports_a_popular_scope():
    demand = DemandAssertion(
        demand_id="d2",
        label="fund the clinic, and the school too",
        scope=DemandScope.POPULAR,
        scope_evidence=[SPAN],
        chain=ChainEvidence(
            linked_demand_ids=["d1", "d2"],
            links=["d1 and d2 oppose the same budget cut, span chars 0-80"],
        ),
        satisfaction=Satisfaction.PENDING,
        satisfaction_source=SatisfactionSource.OBSERVED,
        satisfaction_evidence=[SPAN],
    )
    assert demand.scope is DemandScope.POPULAR


def test_a_single_demand_cannot_be_popular():
    """The exact error the issue describes: one demand, or one edge, is not an equivalential chain."""
    with pytest.raises(ValidationError, match="at least two distinct demands"):
        DemandAssertion(
            demand_id="d1",
            label="fund the clinic",
            scope=DemandScope.POPULAR,
            scope_evidence=[SPAN],
            chain=ChainEvidence(linked_demand_ids=["d1"], links=["self"]),
            satisfaction=Satisfaction.PENDING,
            satisfaction_source=SatisfactionSource.OBSERVED,
            satisfaction_evidence=[SPAN],
        )


def test_co_occurrence_is_reported_as_undetermined_with_a_reason_not_as_articulation():
    demand = DemandAssertion(
        demand_id="d1",
        label="fund the clinic",
        scope=DemandScope.UNDETERMINED,
        scope_reason="three demands appear in one document; no link between them is stated",
        satisfaction=Satisfaction.NOT_ESTABLISHED,
        satisfaction_reason="no response in the material within the window",
    )
    assert not demand.established
    record = demand.as_record()
    assert record["scope"]["role"] == "undetermined"
    assert record["satisfaction"]["verdict"] == "not_established"


def test_an_undetermined_scope_must_say_why():
    with pytest.raises(ValidationError, match="must say why"):
        DemandAssertion(demand_id="d1", label="x", scope=DemandScope.UNDETERMINED)


def test_a_satisfaction_verdict_needs_a_span_and_a_source():
    # The scope abstention is supplied so the failure under test is the satisfaction rule, not the scope one.
    with pytest.raises(ValidationError, match="needs an evidence span"):
        DemandAssertion(
            demand_id="d1",
            label="x",
            scope_reason="single demand, no chain",
            satisfaction=Satisfaction.MET,
        )
    with pytest.raises(ValidationError, match="observed or merely claimed"):
        DemandAssertion(
            demand_id="d1",
            label="x",
            scope_reason="single demand, no chain",
            satisfaction=Satisfaction.MET,
            satisfaction_evidence=[SPAN],
        )


def test_a_claimed_satisfaction_is_marked_as_claimed():
    """A speaker saying 'they answered us' is evidence of the claim, not of the answer."""
    demand = DemandAssertion(
        demand_id="d1",
        label="fund the clinic",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.MET,
        satisfaction_source=SatisfactionSource.CLAIMED,
        satisfaction_evidence=[SPAN],
    )
    assert demand.as_record()["satisfaction"]["source"] == "claimed"


def test_partial_fulfilment_is_its_own_verdict():
    demand = DemandAssertion(
        demand_id="d1",
        label="fund the clinic",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.PARTIAL,
        satisfaction_source=SatisfactionSource.OBSERVED,
        satisfaction_evidence=[SPAN],
    )
    assert demand.satisfaction is Satisfaction.PARTIAL


def test_a_determined_scope_needs_a_span():
    with pytest.raises(ValidationError, match="needs at least one evidence span"):
        DemandAssertion(demand_id="d1", label="x", scope=DemandScope.DEMOCRATIC)


def test_the_record_keeps_the_abstention_rather_than_dropping_the_field():
    demand = DemandAssertion(
        demand_id="d1",
        label="x",
        satisfaction=Satisfaction.NOT_ESTABLISHED,
        satisfaction_reason="no addressee response located",
        scope_reason="single demand, no chain evidence",
    )
    record = demand.as_record()
    assert record["kind"] == "demand"
    assert record["satisfaction"]["verdict"] == "not_established"
    assert record["satisfaction"]["reason"]
    assert record["review_status"] == "provisional"
