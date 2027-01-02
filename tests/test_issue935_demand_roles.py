"""Demand scope and satisfaction (#925, #935): the cases the theory requires, on synthetic input.

Each test pins a rule the issues name explicitly, because the attractive wrong inference is always the same:
treating co-occurrence as articulation, or silence as dissatisfaction.
"""

from __future__ import annotations

from typing import Any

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


# --- Reconciliation with the additive locked DemandClaim (#929, Stage 2) ----------
# The standalone contract and the locked `demand_claim` must land on the same canonical
# metadata shape. These tests pin the ONE crosswalk; see `demand_roles.py`.

from laclaugpt_data_analysis.analysis.demand_roles import (  # noqa: E402
    CROSSWALK_SUPPLIED_KEYS,
    demand_assertion_canonical_metadata,
)


def _demand_assertion(**kw: Any) -> DemandAssertion:
    """A valid assertion with sensible defaults; tests override what they probe."""
    defaults = dict(
        demand_id="d1",
        label="x",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.NOT_ESTABLISHED,
        satisfaction_reason="no response located",
    )
    defaults.update(kw)
    return DemandAssertion(**defaults)


def test_crosswalk_covers_every_value_one_to_one():
    """No value in either vocabulary may drift: each enum member maps 1:1."""
    # Scope: the locked vocabulary uses explicit cannot-tell values.
    assert demand_assertion_canonical_metadata(_demand_assertion())["scope"] == "democratic"
    assert (
        demand_assertion_canonical_metadata(
            _demand_assertion(
                scope=DemandScope.POPULAR,
                chain=ChainEvidence(
                    linked_demand_ids=["d1", "d2"], links=["d1 and d2 share an addressee"]
                ),
            )
        )["scope"]
        == "popular"
    )
    assert (
        demand_assertion_canonical_metadata(
            _demand_assertion(scope=DemandScope.UNDETERMINED, scope_reason="no links located")
        )["scope"]
        == "not_decidable"
    )

    # Satisfaction: met/refused/partial/pending keep their senses; abstention is a value.
    for source_enum, locked_value in (
        (Satisfaction.MET, "satisfied"),
        (Satisfaction.REFUSED, "refused"),
        (Satisfaction.PARTIAL, "partially_satisfied"),
        (Satisfaction.PENDING, "pending"),
        (Satisfaction.NOT_ESTABLISHED, "not_recorded"),
    ):
        kwargs = dict(satisfaction=source_enum)
        if source_enum is not Satisfaction.NOT_ESTABLISHED:
            kwargs.update(
                satisfaction_source=SatisfactionSource.OBSERVED,
                satisfaction_evidence=[SPAN],
            )
        assert (
            demand_assertion_canonical_metadata(_demand_assertion(**kwargs))["satisfaction"]
            == locked_value
        )

    # Source: reported vs observed response evidence survives into the locked vocabulary.
    assert (
        demand_assertion_canonical_metadata(
            _demand_assertion(
                satisfaction=Satisfaction.MET,
                satisfaction_source=SatisfactionSource.CLAIMED,
                satisfaction_evidence=[SPAN],
            )
        )["satisfaction_source"]
        == "claimed"
    )

    # Every canonical key is one the locked projection itself supplies.
    assert set(CROSSWALK_SUPPLIED_KEYS) == {
        "scope",
        "satisfaction",
        "satisfaction_source",
        "in_chain",
        "addressee",
    }


def test_same_facts_land_on_the_same_canonical_metadata():
    """A demand expressed in both contracts reaches the same analysis.demands[].metadata."""
    from laclaugpt_data_analysis.canonical import CanonicalRecord
    from laclaugpt_data_analysis.stages.postprocess import postprocess_record
    from laclaugpt_data_analysis.stages.proposals import DiscourseProposal, SummaryProposal

    text = "The tenants ask the council to freeze rents for two years."
    label = "freeze rents for two years"
    scope = "democratic"
    satisfaction = "pending"
    satisfaction_source = "claimed"
    addressee = "the council"

    # Locked path: DiscursiveElement carries the reading, the canonical projection copies it.
    record = CanonicalRecord(source_url="https://example.org/rents")
    record.content.text = text
    proposal = DiscourseProposal.model_validate(
        {
            "demands": [
                {
                    "label": label,
                    "evidence": [text],
                    "scope": scope,
                    "satisfaction": satisfaction,
                    "satisfaction_source": satisfaction_source,
                    "in_chain": False,
                    "addressee": addressee,
                }
            ]
        }
    )
    canonical = postprocess_record(record, SummaryProposal(), proposal)
    metadata = canonical.analysis.demands[0].metadata

    # Standalone path: the same facts as a DemandAssertion, through the ONE crosswalk.
    assertion = DemandAssertion(
        demand_id="d1",
        label=label,
        addressee=addressee,
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.PENDING,
        satisfaction_source=SatisfactionSource.CLAIMED,
        satisfaction_evidence=[SPAN],
    )
    crosswalk_metadata = demand_assertion_canonical_metadata(assertion)

    # The canonical record adds its own envelope keys; every crosswalk key must land
    # with the same value on the demand object.
    for key, value in crosswalk_metadata.items():
        assert metadata.get(key) == value
    assert set(crosswalk_metadata) == {
        "scope",
        "satisfaction",
        "satisfaction_source",
        "in_chain",
        "addressee",
    }


def test_crosswalk_keeps_the_as_record_shape_unchanged():
    """Reconciliation is additive: the provisional as_record() shape must stay intact."""
    demand = DemandAssertion(
        demand_id="d1",
        label="fund the clinic",
        scope=DemandScope.DEMOCRATIC,
        scope_evidence=[SPAN],
        satisfaction=Satisfaction.REFUSED,
        satisfaction_source=SatisfactionSource.OBSERVED,
        satisfaction_evidence=[SPAN],
    )
    record = demand.as_record()
    assert record["kind"] == "demand"
    assert record["scope"] == {
        "role": "democratic",
        "evidence": [SPAN.model_dump()],
        "chain": None,
        "reason": "",
    }
    assert record["satisfaction"]["verdict"] == "refused"
    assert record["satisfaction"]["source"] == "observed"
