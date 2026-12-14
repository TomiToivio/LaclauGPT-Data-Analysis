"""Stage 2 step 2 as a canonical document (#929, #925).

Every fixture is synthetic. The rules pinned here are the ones the review specification and
issue #925 name explicitly:

* a projection document has a stable identity, the exact prompt hashes it was produced under,
  and an evidence receipt that can prove a named evidence item is unchanged;
* graph node ids carry their source, so two documents' ``n1`` are never the same node;
* a known satisfaction needs a basis, a popular demand needs a linked demand, and a supported
  populist candidate needs a frontier and symbolic consolidation each with its own evidence;
* the dataframe adapter counts roles and satisfactions without inventing zeroes for unmeasured
  fields.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from phase2 import projection as proj  # noqa: E402

STEP2 = proj._step2()
STEP1 = proj._step1()
InputRecord = STEP1.InputRecord
Evidence = STEP1.Evidence
Candidate = STEP1.Candidate
Relation = STEP1.Relation
SignifierRole = STEP1.SignifierRole
PopulistLogic = STEP1.PopulistLogic
StructuredProjection = STEP2.StructuredProjection
DemandAssessment = STEP2.DemandAssessment


def evidence(id_, text, kind="source_text", source="synthetic:primary"):
    return Evidence(id=id_, source_id=source, text=text, locator=f"line {id_}", kind=kind)


def record():
    return InputRecord(
        source_id="synthetic:primary",
        evidence=[
            evidence("e1", "Tenants need the repairs finished."),
            evidence("e2", "Care workers need fair pay."),
            evidence("e3", "Together we demand housing that works for everyone."),
        ],
    )


def base_projection(**overrides):
    """A minimal internally valid projection; overrides replace top-level fields."""
    data = {
        "source_id": "synthetic:primary",
        "nodes": [
            Candidate(
                id="n1",
                label="repairs",
                kind="demand",
                interpretation="A claim.",
                evidence_ids=["e1"],
            ),
            Candidate(
                id="n2",
                label="fair pay",
                kind="demand",
                interpretation="A claim.",
                evidence_ids=["e2"],
            ),
            Candidate(
                id="n3",
                label="the people",
                kind="collective_identity",
                interpretation="A claim.",
                evidence_ids=["e3"],
            ),
            Candidate(
                id="n4",
                label="housing for everyone",
                kind="signifier",
                interpretation="A claim.",
                evidence_ids=["e3"],
            ),
        ],
        "relations": [
            Relation(
                source="n1",
                target="n2",
                kind="equivalence",
                interpretation="Linked.",
                evidence_ids=["e3"],
            ),
        ],
        "signifier_roles": [
            SignifierRole(
                node_id="n4",
                role="nodal",
                configuration="primary",
                interpretation="Organises.",
                evidence_ids=["e3"],
            ),
        ],
        "populist_logic": PopulistLogic(
            verdict="not_supported",
            explanation="No consolidated frontier asserted here.",
            evidence_ids=["e3"],
            people_id=None,
            frontier_id=None,
            demand_ids=[],
        ),
        "hegemonic_candidate": None,
        "interpretation": "A synthetic reading.",
        "limitations": ["Single synthetic document."],
        "demand_assessments": [
            DemandAssessment(
                demand_id="n1",
                role="popular",
                satisfaction="unknown",
                response_basis="unknown",
                claimant="tenants",
                addressee="the council",
                scope="local",
                explanation="Linked to fair pay in the same chain.",
                evidence_ids=["e1", "e3"],
            ),
            DemandAssessment(
                demand_id="n2",
                role="popular",
                satisfaction="unknown",
                response_basis="unknown",
                claimant="care workers",
                addressee="the state",
                scope="national",
                explanation="Linked to repairs.",
                evidence_ids=["e2", "e3"],
            ),
        ],
        "symbolic_consolidation_evidence_ids": [],
        "frontier_evidence_ids": [],
    }
    data.update(overrides)
    return StructuredProjection(**data)


def build(projection=None, **kwargs):
    return proj.build_projection_document(
        record(),
        projection or base_projection(),
        model="synthetic-model",
        project_id="ai26",
        collection_id="ai26",
        **kwargs,
    )


def test_document_has_stable_identity_and_both_prompt_hashes():
    document = build()
    first = document["analysis_id"]
    again = build(created_at=document["created_at"])["analysis_id"]

    assert first == again
    assert len(first) == 32
    hashes = document["provenance"]["prompt_hashes"]
    assert len(hashes["step1_sha256"]) == 64
    assert len(hashes["step2_sha256"]) == 64
    # The two prompts are different artefacts and must not hash the same.
    assert hashes["step1_sha256"] != hashes["step2_sha256"]


def test_evidence_receipt_proves_a_named_item_and_lists_context_separately():
    receipt = build()["evidence_receipt"]

    assert receipt["source_evidence_ids"] == ["e1", "e2", "e3"]
    assert receipt["context_evidence_ids"] == []
    assert set(receipt["evidence_sha256"]) == {"e1", "e2", "e3"}
    assert len(receipt["input_sha256"]) == 64


def test_a_changed_evidence_item_changes_only_its_own_digest():
    before = build()["evidence_receipt"]["evidence_sha256"]
    changed = record()
    changed.evidence[1] = evidence("e2", "Care workers need shorter hours.")
    after = proj.evidence_receipt(changed)["evidence_sha256"]

    assert before["e1"] == after["e1"]
    assert before["e2"] != after["e2"]


def test_graph_ids_carry_their_source_so_two_documents_never_share_a_node():
    one = build()["graph"]
    other_record = record()
    other_record.source_id = "synthetic:secondary"
    other_record.evidence = [
        evidence("e1", "A different claim.", source="synthetic:secondary"),
    ]
    other = proj.graph_projection(
        base_projection(source_id="synthetic:secondary"), source_id="synthetic:secondary"
    )

    assert all(node["id"].startswith("stage2:synthetic:primary:") for node in one["nodes"])
    assert all(node["id"].startswith("stage2:synthetic:secondary:") for node in other["nodes"])
    assert not {n["id"] for n in one["nodes"]} & {n["id"] for n in other["nodes"]}


def test_merged_labels_produce_one_node_and_no_self_loop():
    projection = base_projection(
        nodes=[
            Candidate(
                id="n1", label="Repairs", kind="demand", interpretation="A.", evidence_ids=["e1"]
            ),
            Candidate(
                id="n2", label="  repairs ", kind="demand", interpretation="A.", evidence_ids=["e1"]
            ),
        ],
        relations=[
            Relation(
                source="n1",
                target="n2",
                kind="equivalence",
                interpretation="Same.",
                evidence_ids=["e1"],
            )
        ],
        demand_assessments=[],
        signifier_roles=[],
    )
    graph = proj.graph_projection(projection, source_id="synthetic:primary")

    assert len(graph["nodes"]) == 1
    assert graph["edges"] == []


def test_popular_demand_without_a_linked_demand_is_refused():
    projection = base_projection(
        relations=[],
        signifier_roles=[],
        demand_assessments=[
            DemandAssessment(
                demand_id="n1",
                role="popular",
                satisfaction="unknown",
                response_basis="unknown",
                claimant=None,
                addressee=None,
                scope="local",
                explanation="Unlinked.",
                evidence_ids=["e1"],
            )
        ],
    )
    with pytest.raises(ValueError, match="Popular demand requires linked demands"):
        build(projection)


def test_known_satisfaction_requires_a_basis():
    projection = base_projection(
        demand_assessments=[
            DemandAssessment(
                demand_id="n1",
                role="democratic",
                satisfaction="fulfilled",
                response_basis="unknown",
                claimant=None,
                addressee=None,
                scope="local",
                explanation="Claimed done.",
                evidence_ids=["e1"],
            )
        ]
    )
    with pytest.raises(ValueError, match="Known response requires evidence basis"):
        build(projection)


def test_supported_populist_candidate_needs_frontier_and_consolidation():
    projection = base_projection(
        populist_logic=PopulistLogic(
            verdict="supported_candidate",
            explanation="A people is named.",
            evidence_ids=["e3"],
            people_id="n3",
            frontier_id="n1",
            demand_ids=["n1", "n2"],
        ),
        symbolic_consolidation_evidence_ids=[],
        frontier_evidence_ids=["e3"],
    )
    with pytest.raises(ValueError, match="Missing frontier or symbolic consolidation evidence"):
        build(projection)


def test_context_evidence_alone_cannot_carry_an_interpretation():
    with_context = InputRecord(
        source_id="synthetic:primary",
        evidence=[
            evidence("e1", "Tenants need the repairs finished."),
            evidence("c1", "Background context.", kind="context"),
        ],
    )
    projection = base_projection(
        nodes=[
            Candidate(
                id="n1", label="repairs", kind="demand", interpretation="A.", evidence_ids=["c1"]
            )
        ],
        relations=[],
        signifier_roles=[],
        demand_assessments=[],
        populist_logic=PopulistLogic(
            verdict="not_supported",
            explanation="Nothing asserted.",
            evidence_ids=["e1"],
            people_id=None,
            frontier_id=None,
            demand_ids=[],
        ),
    )
    with pytest.raises(ValueError, match="source evidence"):
        proj.build_projection_document(
            with_context, projection, model="m", project_id="ai26", collection_id="ai26"
        )


def test_a_document_that_disagrees_with_its_own_receipt_is_refused():
    document = build()
    document["evidence_receipt"]["input_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="disagree about the input digest"):
        proj.validate_projection_document(document)


def test_dataframe_counts_roles_and_satisfactions():
    frame = proj.documents_to_frame([build(), build(created_at="2026-12-14T00:00:00+00:00")])

    assert len(frame) == 2
    assert frame.loc[0, "demand_count"] == 2
    assert frame.loc[0, "demand_role_popular"] == 2
    assert frame.loc[0, "demand_role_democratic"] == 0
    assert frame.loc[0, "demand_satisfaction_unknown"] == 2
    assert frame.loc[0, "populist_verdict"] == "not_supported"
    assert frame.loc[0, "stage"] == "stage2_step2"


def test_dataframe_keeps_its_columns_when_there_are_no_documents():
    frame = proj.documents_to_frame([])

    assert len(frame) == 0
    assert "demand_role_popular" in frame.columns
