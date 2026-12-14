"""The demand reaches the canonical record (#918).

`DiscourseProposal.demands` existed and was read by the discourse stage, but no projection wrote
it to `AnalysisSection`, so a reading that identified the demands of a text lost them at the one
place every consumer reads. These tests pin the projection and, just as importantly, pin what the
field does *not* claim: no democratic/popular kind and no satisfaction status, because no stage
produces either.
"""

from __future__ import annotations

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.stage3.knot.from_analyses import build_knot
from laclaugpt_data_analysis.stages.postprocess import postprocess_record
from laclaugpt_data_analysis.stages.proposals import DiscourseProposal, SummaryProposal

TEXT = (
    "The tenants' association demands that the council publish the rental contracts. "
    "It also demands a freeze on rent increases for the next two years."
)


def _record() -> CanonicalRecord:
    record = CanonicalRecord(source_url="https://example.org/rents")
    record.content.text = TEXT
    return record


def _proposal(evidence: list[str]) -> DiscourseProposal:
    return DiscourseProposal.model_validate(
        {
            "demands": [
                {"label": "Publish the rental contracts", "evidence": [evidence[0]]},
                {"label": "Freeze rent increases for two years", "evidence": [evidence[1]]},
            ]
        }
    )


def test_demands_reach_the_canonical_record_with_their_evidence():
    record = _record()
    evidence = [TEXT, "It also demands a freeze on rent increases for the next two years."]
    result = postprocess_record(record, SummaryProposal(), _proposal(evidence))

    assert [item.label for item in result.analysis.demands] == [
        "Publish the rental contracts",
        "Freeze rent increases for two years",
    ]
    assert {item.kind for item in result.analysis.demands} == {"demand"}
    assert {item.review_status for item in result.analysis.demands} == {"PROVISIONAL"}
    evidence_ids = {item.evidence_id for item in result.evidence}
    for demand in result.analysis.demands:
        assert demand.evidence_ids, "a demand without evidence is an assertion, not a reading"
        assert set(demand.evidence_ids) <= evidence_ids


def test_demands_survive_a_json_round_trip():
    record = _record()
    evidence = [TEXT, "It also demands a freeze on rent increases for the next two years."]
    result = postprocess_record(record, SummaryProposal(), _proposal(evidence))
    restored = CanonicalRecord.model_validate_json(result.model_dump_json())
    assert len(restored.analysis.demands) == 2


def test_a_record_without_demands_says_so_by_being_empty():
    record = _record()
    result = postprocess_record(record, SummaryProposal(), DiscourseProposal())
    assert result.analysis.demands == []


def test_the_field_does_not_invent_a_kind_or_a_satisfaction_status():
    """The gap #918 must not paper over.

    No stage distinguishes a democratic demand (isolated) from a popular one (articulated in a
    chain), and nothing records whether a demand was satisfied. Writing an always-present `kind`
    key would make every record look classified-but-null, which reads downstream as "not yet
    classified" when the truth is "never asked".
    """
    record = _record()
    evidence = [TEXT, "It also demands a freeze on rent increases for the next two years."]
    result = postprocess_record(record, SummaryProposal(), _proposal(evidence))

    for demand in result.analysis.demands:
        assert "demand_kind" not in demand.metadata
        assert "satisfied" not in demand.metadata
        assert "satisfaction" not in demand.metadata
        # The one metadata key `_objects` always sets, and it is about corpus scope, not theory.
        assert demand.metadata.get("corpus_validation_required") is False


def test_the_historical_record_without_the_field_still_loads():
    """A record written before #918 must not become unreadable."""
    payload = CanonicalRecord(source_url="https://example.org/old").model_dump(mode="json")
    payload["analysis"].pop("demands", None)
    restored = CanonicalRecord.model_validate(payload)
    assert restored.analysis.demands == []


def test_demands_reach_the_knot_extraction():
    record = _record()
    evidence = [TEXT, "It also demands a freeze on rent increases for the next two years."]
    result = postprocess_record(record, SummaryProposal(), _proposal(evidence))
    knot = build_knot([result.model_dump(mode="json")], project_id="ai26")
    demand_labels = {
        component.label
        for component in knot.components
        if component.label
        in {"Publish the rental contracts", "Freeze rent increases for two years"}
    }
    assert demand_labels == {"Publish the rental contracts", "Freeze rent increases for two years"}
