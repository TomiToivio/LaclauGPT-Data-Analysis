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


# --- persistence: the actual writer, idempotent, and honest about privacy ------------------------


class FakeCollection:
    """The two methods phase2.store uses, with real upsert semantics and no server."""

    name = "phase2__projections"

    def __init__(self):
        self.docs = {}
        self.indexes = []

    def update_one(self, filter, update, upsert=False):
        key = filter["analysis_id"]
        inserted = key not in self.docs
        doc = dict(update.get("$set") or {})
        if inserted:
            doc.update(update.get("$setOnInsert") or {})
        else:
            doc["created_at"] = self.docs[key].get("created_at")
        self.docs[key] = doc
        return type(
            "R",
            (),
            {
                "upserted_id": key if inserted else None,
                "upserted_count": 1 if inserted else 0,
                "matched_count": 0 if inserted else 1,
            },
        )()

    def find_one(self, filter):
        return self.docs.get(filter["analysis_id"])

    def create_index(self, keys, unique=False, name=None):
        self.indexes.append(name or str(keys))
        return name


def test_save_writes_a_validated_document_and_reads_it_back():
    collection = FakeCollection()
    document = build()

    summary = proj.save(collection, document)

    assert summary["inserted"] is True
    assert summary["stage"] == proj.STAGE
    stored = proj.load(collection, document["analysis_id"])
    assert stored is not None
    assert stored["analysis_id"] == document["analysis_id"]
    assert stored["evidence_receipt"]["source_evidence_ids"] == ["e1", "e2", "e3"]


def test_saving_the_same_reading_twice_is_idempotent():
    collection = FakeCollection()
    first = build(created_at="2026-12-14T10:00:00+00:00")
    proj.save(collection, first)
    second = build(created_at="2026-12-14T18:00:00+00:00")
    summary = proj.save(collection, second)

    assert summary["inserted"] is False
    assert len(collection.docs) == 1
    # The first observation time survives: a re-run is the same reading, not a new one.
    assert collection.docs[first["analysis_id"]]["created_at"] == "2026-12-14T10:00:00+00:00"


def test_a_different_model_is_a_different_document():
    collection = FakeCollection()
    proj.save(collection, build())
    proj.save(
        collection,
        proj.build_projection_document(
            record(),
            base_projection(),
            model="another-model",
            project_id="ai26",
            collection_id="ai26",
        ),
    )

    assert len(collection.docs) == 2


def test_save_refuses_an_invalid_document_before_writing():
    collection = FakeCollection()
    document = build()
    document["evidence_receipt"]["input_sha256"] = "0" * 64

    with pytest.raises(ValueError, match="disagree about the input digest"):
        proj.save(collection, document)
    assert collection.docs == {}


def test_a_document_carries_no_source_text():
    document = build()

    proj.check_privacy(document)
    for node in document["graph"]["nodes"]:
        assert "text" not in node
    assert "text" not in document["evidence_receipt"]


def test_privacy_check_refuses_an_embedded_source_text():
    document = build()
    document["graph"]["nodes"][0]["text"] = "Verbatim source text must not be duplicated here."

    with pytest.raises(ValueError, match="carries text"):
        proj.check_privacy(document)


def test_context_off_by_default_and_named_when_used():
    assert build()["context_status"] == "none"
    with_context = proj.build_projection_document(
        InputRecord(
            source_id="synthetic:primary",
            evidence=[
                evidence("e1", "Tenants need the repairs finished."),
                evidence("e2", "Care workers need fair pay."),
                evidence("e3", "Together we demand housing that works for everyone."),
                evidence("c1", "Reviewed background context.", kind="context"),
            ],
        ),
        base_projection(),
        model="synthetic-model",
        project_id="ai26",
        collection_id="ai26",
        context_status="prefetch",
    )
    assert with_context["context_status"] == "prefetch"
    assert with_context["evidence_receipt"]["context_evidence_ids"] == ["c1"]
    # Context is named separately and can never discharge source evidence.
    assert with_context["evidence_receipt"]["source_evidence_ids"] == ["e1", "e2", "e3"]


def test_a_denied_context_is_not_the_same_state_as_off():
    denied = proj.build_projection_document(
        record(),
        base_projection(),
        model="m",
        project_id="ai26",
        collection_id="ai26",
        context_status="denied",
    )
    assert denied["context_status"] == "denied"
    assert denied["context_status"] != build()["context_status"]


def test_context_prefetch_without_context_evidence_is_refused():
    document = build()
    document["context_status"] = "prefetch"

    with pytest.raises(ValueError, match="no context evidence"):
        proj.check_context(document)


def test_context_evidence_must_be_named_by_the_state():
    document = build()
    document["evidence_receipt"]["context_evidence_ids"] = ["c1"]

    with pytest.raises(ValueError, match="must name it"):
        proj.check_context(document)


def test_unknown_context_state_is_refused():
    document = build()
    document["context_status"] = "maybe"

    with pytest.raises(ValueError, match="unknown context_status"):
        proj.check_context(document)


def test_projections_get_their_own_collection_from_the_shared_registry():
    from laclaugpt_data_analysis.distributed import ProjectNamespace

    assert proj.collection_name() == "phase2__projections"
    assert proj.collection_name("ai26") == ProjectNamespace(project_id="ai26").mongo_collection(
        proj.PROJECTION_KIND
    )
