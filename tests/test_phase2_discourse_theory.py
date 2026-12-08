"""Phase 2 structural tests (#802): normalisation, document building, persistence, context.

No model is called and no server is contacted. The locked Stage 2 module is imported read-only;
its behaviour is not modified.
"""

from __future__ import annotations

import pytest
from phase2 import graph_context, normalization, store, structured_output
from phase2.schema import (
    DiscourseAnalysis,
    InputRecord,
    analysis_id,
    document_schema,
    validate_document,
)


def _evidence():
    return {
        "source_id": "src-1",
        "evidence": [
            {
                "id": "e1",
                "source_id": "src-1",
                "text": "Hallitus leikkaa koulutuksesta.",
                "locator": "0:31",
                "kind": "source_text",
            },
            {
                "id": "e2",
                "source_id": "src-1",
                "text": "Meidän on puolustettava työntekijöitä.",
                "locator": "32:70",
                "kind": "source_text",
            },
        ],
    }


def _result(**overrides):
    payload = {
        "source_id": "src-1",
        "nodes": [
            {
                "id": "n1",
                "label": "Koulutusleikkaukset",
                "kind": "demand",
                "interpretation": "A demand against cuts.",
                "evidence_ids": ["e1"],
            },
            {
                "id": "n2",
                "label": "koulutusleikkaukset ",
                "kind": "demand",
                "interpretation": "Same demand, spelled differently.",
                "evidence_ids": ["e2"],
            },
            {
                "id": "n3",
                "label": "Työntekijät",
                "kind": "collective_identity",
                "interpretation": "The people invoked.",
                "evidence_ids": ["e2"],
            },
            {
                "id": "n4",
                "label": "työntekijät",
                "kind": "signifier",
                "interpretation": "The signifier carrying it.",
                "evidence_ids": ["e2"],
            },
        ],
        "relations": [
            {
                "source": "n1",
                "target": "n2",
                "kind": "equivalence",
                "interpretation": "Mergeable loop.",
                "evidence_ids": ["e1"],
            },
            {
                "source": "n1",
                "target": "n3",
                "kind": "articulates",
                "interpretation": "The demand is tied to the people.",
                "evidence_ids": ["e1", "e2"],
            },
        ],
        "signifier_roles": [
            {
                "node_id": "n4",
                "role": "tendentially_empty",
                "configuration": "popular",
                "interpretation": "Names the chain.",
                "evidence_ids": ["e2"],
            },
        ],
        "populist_logic": {
            "verdict": "not_supported",
            "explanation": "One demand only.",
            "evidence_ids": ["e1"],
            "people_id": "n3",
            "frontier_id": None,
            "demand_ids": ["n1", "n2"],
        },
        "hegemonic_candidate": None,
        "interpretation": "A single demand addressed to the government.",
        "limitations": ["One short source."],
    }
    payload.update(overrides)
    return DiscourseAnalysis.model_validate(payload)


def test_labels_normalise_without_losing_finnish_letters():
    assert normalization.normalize_label("  Tekoäly.  ") == "tekoäly"
    assert normalization.normalize_label("TYÖNTEKIJÄT") == "työntekijät"
    assert normalization.normalize_label("“Koulutus”") == "koulutus"


def test_same_label_merges_only_within_the_same_kind():
    result = _result()
    merged, mapping, merges = normalization.merge_nodes(list(result.nodes))
    assert mapping["n2"] == "n1"
    assert len(merged) == 3  # n1+n2 collapse; n3 and n4 stay separate kinds
    assert any(m.kind == "demand" for m in merges)


def test_remap_drops_the_self_loop_a_merge_creates_and_unions_evidence():
    merged, merges = normalization.remap_analysis(_result())
    assert [edge.source for edge in merged.relations] == ["n1"]
    assert merged.populist_logic.demand_ids == ["n1"]
    assert set(merged.nodes[0].evidence_ids) == {"e1", "e2"}
    assert merges


def test_document_is_valid_and_identity_is_stable():
    record = InputRecord.model_validate(_evidence())
    doc = structured_output.build_document(
        record, _result(), model="test-model", project_id="ai26", collection_id="ai26"
    )
    validate_document(doc)
    again = structured_output.build_document(
        record, _result(), model="test-model", project_id="ai26", collection_id="ai26"
    )
    assert (
        doc["analysis_id"]
        == again["analysis_id"]
        == analysis_id("ai26", "src-1", doc["prompt_version"], "test-model")
    )
    assert doc["provenance"]["normalization_merged"] == 1
    assert doc["analysis"]["populist_logic"]["demand_ids"] == ["n1"]


def test_a_merge_that_would_invalidate_the_theory_rules_is_refused():
    """Two 'demands' that are one demand cannot support a populist reading after normalisation."""
    record = InputRecord.model_validate(_evidence())
    supported = _result(
        populist_logic={
            "verdict": "supported_candidate",
            "explanation": "Two demands linked through a common exclusion.",
            "evidence_ids": ["e1"],
            "people_id": "n3",
            "frontier_id": "n1",
            "demand_ids": ["n1", "n2"],
        }
    )
    with pytest.raises(ValueError):
        structured_output.build_document(
            record, supported, model="m", project_id="ai26", collection_id="ai26"
        )


class _FakeResult:
    def __init__(self, inserted: bool):
        self.upserted_id = "new" if inserted else None
        self.upserted_count = 1 if inserted else 0
        self.matched_count = 0 if inserted else 1


class _FakeCollection:
    def __init__(self):
        self.docs = {}

    def update_one(self, filter, update, upsert=False):
        key = filter["analysis_id"]
        inserted = key not in self.docs
        doc = dict(update.get("$set") or {})
        if inserted:
            doc.update(update.get("$setOnInsert") or {})
        else:
            doc["created_at"] = self.docs[key].get("created_at")
        self.docs[key] = doc
        return _FakeResult(inserted)

    def find_one(self, filter):
        return self.docs.get(filter["analysis_id"])


def test_upsert_replaces_and_keeps_the_first_created_at():
    record = InputRecord.model_validate(_evidence())
    doc = structured_output.build_document(
        record,
        _result(),
        model="m",
        project_id="ai26",
        collection_id="ai26",
        created_at="2026-12-08T10:00:00+00:00",
    )
    collection = _FakeCollection()
    first = store.upsert_document(collection, doc)
    assert first["inserted"] is True

    later = dict(doc, created_at="2026-12-09T10:00:00+00:00")
    second = store.upsert_document(collection, later)
    assert second["inserted"] is False
    assert (
        collection.find_one({"analysis_id": doc["analysis_id"]})["created_at"]
        == "2026-12-08T10:00:00+00:00"
    )


class _DisabledClient:
    def query(self, *args, **kwargs):
        raise RuntimeError("AI26 FalkorDB access is disabled")


def test_graph_context_is_optional_and_never_breaks_a_run():
    assert graph_context.context_for(_DisabledClient(), ["Työntekijät"]) == []
    assert graph_context.render_context([]) == ""


def test_schema_json_is_generated_from_the_locked_model():
    schema = document_schema()
    assert schema["properties"]["schema_version"]["const"] == "phase2-1"
    assert "DiscourseAnalysis" in str(schema["properties"]["analysis"]) or "nodes" in str(
        schema["properties"]["analysis"]
    )
