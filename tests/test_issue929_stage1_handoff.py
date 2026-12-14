"""The Stage 1 → Stage 2 handoff (#929).

Synthetic Stage 1 payloads only. The rules pinned here are the ones that decide whether a Stage 2
reading can be trusted at all:

* Stage 1's *readings* are interpretations and never become Stage 2 evidence;
* a missing modality is recorded, never turned into a fabricated evidence item;
* an evidence item's Stage 2 text is its Stage 1 description verbatim — nothing is composed;
* with no citable source evidence there is no handoff, rather than an empty record.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from phase2 import handoff  # noqa: E402


def payload(*, video_status="available", evidence=None, observations=None, readings=None):
    return {
        "schema_version": "stage1.multimodal/1",
        "analysis": "Approved Stage 1 reading of a synthetic record.",
        "assets": [
            {
                "id": "a1",
                "kind": "transcript",
                "origin": "whisper",
                "status": "available",
                "duration_ms": 60000,
            },
            {
                "id": "a2",
                "kind": "video",
                "origin": "source",
                "status": video_status,
                "duration_ms": 60000,
            },
        ],
        "evidence": evidence
        if evidence is not None
        else [
            {
                "id": "e1",
                "asset_id": "a1",
                "kind": "speech",
                "locator": "segment 3",
                "start_ms": 12000,
                "end_ms": 15000,
                "timing": "measured",
                "description": "Tenants need the repairs finished.",
                "language": "en",
            }
        ],
        "observations": observations
        if observations is not None
        else [
            {
                "id": "o1",
                "mode": "speech",
                "text": "A speaker addresses an assembled group.",
                "evidence_ids": ["e1"],
            }
        ],
        "readings": readings
        if readings is not None
        else [
            {
                "id": "r1",
                "kind": "social_semiotic",
                "claim": "The framing constructs the speaker as a representative.",
                "observation_ids": ["o1"],
            }
        ],
        "limitations": ["One synthetic record."],
        "unmapped": [],
    }


def test_source_evidence_and_observations_reach_stage_two_with_verbatim_text():
    record, receipt = handoff.to_stage2_record(payload(), source_id="synthetic:primary")

    assert receipt["source_evidence_count"] == 1
    assert receipt["observation_count"] == 1
    by_id = {item.id: item for item in record.evidence}
    assert by_id["s1e:e1"].text == "Tenants need the repairs finished."
    assert by_id["s1e:e1"].kind == "source_text"
    assert by_id["s1o:o1"].kind == "stage1_observation"


def test_evidence_keeping_its_measured_times_travels_with_the_locator():
    record, _ = handoff.to_stage2_record(payload(), source_id="synthetic:primary")

    locator = next(item.locator for item in record.evidence if item.id == "s1e:e1")
    assert "segment 3" in locator
    assert "12000-15000 ms" in locator


def test_stage_one_readings_are_withheld_never_used_as_evidence():
    record, receipt = handoff.to_stage2_record(payload(), source_id="synthetic:primary")

    assert receipt["withheld_readings"] == [{"id": "r1", "kind": "social_semiotic"}]
    assert all("representative" not in item.text for item in record.evidence)


def test_a_missing_modality_is_recorded_and_produces_no_fabricated_evidence():
    record, receipt = handoff.to_stage2_record(
        payload(video_status="not_supplied"), source_id="synthetic:primary"
    )

    assert handoff.absent_modalities(receipt) == ["video:not_supplied"]
    # The absent video contributed nothing to the record; only real, located material did.
    assert {item.kind for item in record.evidence} <= {"source_text", "stage1_observation"}
    assert len(record.evidence) == 2


def test_only_unavailable_evidence_means_no_handoff_at_all():
    evidence_only_video = [
        {
            "id": "e9",
            "asset_id": "a2",
            "kind": "video_interval",
            "locator": "00:10-00:20",
            "start_ms": 10000,
            "end_ms": 20000,
            "timing": "measured",
            "description": "A crowd stands in front of a banner.",
        }
    ]
    # The only evidence points at an inaccessible asset, so there is nothing to cite at all.
    with pytest.raises(ValueError, match="no citable source evidence"):
        handoff.to_stage2_record(
            payload(video_status="inaccessible", evidence=evidence_only_video, observations=[]),
            source_id="synthetic:primary",
        )


def test_dropped_evidence_for_an_unavailable_asset_is_named_in_the_receipt():
    evidence = [
        {
            "id": "e1",
            "asset_id": "a1",
            "kind": "speech",
            "locator": "segment 3",
            "start_ms": 0,
            "end_ms": 1000,
            "timing": "measured",
            "description": "Tenants need the repairs finished.",
        },
        {
            "id": "e9",
            "asset_id": "a2",
            "kind": "video_interval",
            "locator": "00:10-00:20",
            "start_ms": 10000,
            "end_ms": 20000,
            "timing": "measured",
            "description": "A crowd stands in front of a banner.",
        },
    ]
    record, receipt = handoff.to_stage2_record(
        payload(video_status="failed", evidence=evidence, observations=[]),
        source_id="synthetic:primary",
    )

    assert receipt["evidence_dropped_for_unavailable_asset"] == ["e9"]
    assert [item.id for item in record.evidence] == ["s1e:e1"]


def test_a_frame_request_is_not_citable_evidence():
    evidence = [
        {
            "id": "e1",
            "asset_id": "a1",
            "kind": "speech",
            "locator": "segment 3",
            "start_ms": 0,
            "end_ms": 1000,
            "timing": "measured",
            "description": "Tenants need the repairs finished.",
        },
        {
            "id": "e2",
            "asset_id": "a2",
            "kind": "frame_request",
            "locator": "at 00:30",
            "start_ms": 30000,
            "end_ms": 30000,
            "timing": "measured",
            "description": "Take a frame at 30 s.",
        },
    ]
    record, receipt = handoff.to_stage2_record(
        payload(evidence=evidence, observations=[]), source_id="synthetic:primary"
    )

    assert receipt["evidence_dropped_for_kind"] == ["e2"]
    assert [item.id for item in record.evidence] == ["s1e:e1"]


def test_no_citable_source_evidence_means_no_handoff():
    with pytest.raises(ValueError, match="no citable source evidence"):
        handoff.to_stage2_record(
            payload(evidence=[], observations=[]), source_id="synthetic:primary"
        )


def test_the_record_it_returns_is_the_locked_stage_two_contract():
    record, _ = handoff.to_stage2_record(payload(), source_id="synthetic:primary")

    assert record.source_id == "synthetic:primary"
    assert {item.kind for item in record.evidence} <= {
        "source_text",
        "stage1_observation",
        "context",
    }


def test_absent_modalities_are_sorted_and_named():
    record, receipt = handoff.to_stage2_record(
        payload(video_status="not_supplied"), source_id="synthetic:primary"
    )

    assert handoff.absent_modalities(receipt) == ["video:not_supplied"]


def test_the_handoff_receipt_is_stored_with_the_projection():
    from phase2 import projection as proj

    record, receipt = handoff.to_stage2_record(payload(), source_id="synthetic:primary")
    document = proj.build_projection_document(
        record,
        proj_document_projection(),
        model="synthetic-model",
        project_id="ai26",
        collection_id="ai26",
        stage1_receipt=receipt,
    )

    assert document["stage1_handoff"]["unavailable_assets"] == []
    assert document["stage1_handoff"]["source_evidence_ids"] == ["s1e:e1"]
    proj.validate_projection_document(document)


def test_a_handoff_naming_evidence_outside_the_record_is_refused():
    from phase2 import projection as proj

    record, receipt = handoff.to_stage2_record(payload(), source_id="synthetic:primary")
    receipt["source_evidence_ids"] = ["s1e:not-in-this-record"]

    with pytest.raises(ValueError, match="names evidence that is not in this document"):
        proj.build_projection_document(
            record,
            proj_document_projection(),
            model="synthetic-model",
            project_id="ai26",
            collection_id="ai26",
            stage1_receipt=receipt,
        )


def proj_document_projection():
    """The smallest internally valid projection over the handoff record.

    Built from a plain dict and validated by the step-2 model itself: the test must not depend on
    which module object happens to be loaded first, because a second import path would hand it a
    different ``Candidate`` class and every isinstance check would fail for the wrong reason.
    """
    from phase2.projection import _step2

    return _step2().StructuredProjection.model_validate(
        {
            "source_id": "synthetic:primary",
            "nodes": [
                {
                    "id": "n1",
                    "label": "repairs",
                    "kind": "demand",
                    "interpretation": "A claim about repairs.",
                    "evidence_ids": ["s1e:e1"],
                }
            ],
            "relations": [],
            "signifier_roles": [],
            "populist_logic": {
                "verdict": "not_supported",
                "explanation": "Nothing asserted.",
                "evidence_ids": ["s1e:e1"],
                "people_id": None,
                "frontier_id": None,
                "demand_ids": [],
            },
            "hegemonic_candidate": None,
            "interpretation": "A synthetic reading.",
            "limitations": ["Single synthetic record."],
            "demand_assessments": [],
            "symbolic_consolidation_evidence_ids": [],
            "frontier_evidence_ids": [],
        }
    )
