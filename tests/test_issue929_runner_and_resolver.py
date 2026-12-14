"""Runner integration, shared resolver and integrity for the two-stage core (#929, #866, #833).

Three seams are pinned here, each one a place where two working parts had no adapter:

1. **Shared resolver** — ``MergeRegistry`` is the project's resolver, and the core review expects a
   different call shape. Hand-rolled glue is how a second identity path starts, so the adapter is
   tested for what it must *not* do: invent scope, guess a category, or turn an abstention into an
   answer.
2. **Projection integrity** — the richer review projection (#934) must survive into a stored
   document. Coercing it down to the prototype would silently drop the isolation and response
   evidence links the review path exists to keep.
3. **Runner integration** — ``phase2.run`` can build a projection document from a Stage 1 payload
   plus a projection, without calling a model.

Fixtures are synthetic: registry entries and projections are invented, never corpus rows.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from analysis import shared_resolver  # noqa: E402

# --- 1. the shared resolver adapter --------------------------------------------------------------


class FakeResolution:
    def __init__(self, raw, canonical, cid, status, sha, category):
        self.raw_label = raw
        self.canonical_label = canonical
        self.canonical_id = cid
        self.status = status
        self.registry_sha256 = sha
        self.category = category


class FakeRegistry:
    """The shape ``MergeRegistry`` exposes, with the scope it was asked for recorded."""

    sha256 = "sha256:" + "a" * 64

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def resolve(self, category, alias, *, country="", language="", source="", polarity=""):
        self.calls.append({"category": category, "alias": alias, "country": country})
        raw, canonical, cid, status = self.answer
        return FakeResolution(raw, canonical, cid, status, self.sha256, category)


def test_a_settled_alias_returns_the_canonical_identity():
    resolver = shared_resolver.bind(
        FakeRegistry(("Example Org", "Example_Org", "internal:abc", "approved"))
    )

    binding = resolver.resolve("Example Org", scope="ai26")

    assert binding.canonical_id == "internal:abc"
    assert binding.settled is True
    assert binding.as_dict()["canonical_label"] == "Example_Org"


def test_a_proposed_alias_stays_unsettled_and_does_not_rewrite_the_label():
    resolver = shared_resolver.bind(FakeRegistry(("Example Org", "Example_Org", "", "proposed")))

    binding = resolver.resolve("Example Org", scope="ai26")

    assert binding.settled is False
    assert binding.raw_label == "Example Org"


def test_a_review_abstention_is_passed_through_not_resolved():
    resolver = shared_resolver.bind(FakeRegistry(("Example", "Example", "", "review")))

    binding = resolver.resolve("Example")

    assert binding.status == "review"
    assert binding.settled is False
    assert binding.canonical_id == ""


def test_a_project_id_is_never_treated_as_a_country():
    registry = FakeRegistry(("Example Org", "Example_Org", "internal:abc", "approved"))
    resolver = shared_resolver.bind(registry)

    resolver.resolve("Example Org", scope="ai26")

    assert registry.calls[0]["country"] == "", (
        "a project id must not narrow resolution as a country"
    )


def test_a_two_letter_scope_is_treated_as_a_country():
    registry = FakeRegistry(("Example Org", "Example_Org", "internal:abc", "approved"))
    resolver = shared_resolver.bind(registry)

    resolver.resolve("Example Org", scope="fi")

    assert registry.calls[0]["country"] == "FI"


def test_the_category_is_explicit_and_not_guessed():
    registry = FakeRegistry(("Example Person", "Example_Person", "internal:p", "approved"))

    shared_resolver.bind(registry, category="person").resolve("Example Person")
    assert registry.calls[-1]["category"] == "person"

    with pytest.raises(ValueError, match="unsupported resolution category"):
        shared_resolver.bind(registry, category="sentiment")


def test_the_registry_revision_travels_with_every_binding():
    registry = FakeRegistry(("Example Org", "Example_Org", "internal:abc", "approved"))
    binding = shared_resolver.bind(registry).resolve("Example Org")

    assert binding.registry_sha256 == registry.sha256
    assert binding.as_dict()["registry_sha256"] == registry.sha256


# --- 2. projection integrity: the #934 contract must survive -------------------------------------


def projection_contract_payload():
    """A projection that satisfies the #934 review contract: typed relations, a shared subject."""
    return {
        "source_id": "synthetic:primary",
        "nodes": [
            {
                "id": "d1",
                "label": "repairs",
                "kind": "demand",
                "interpretation": "A claim about repairs.",
                "evidence_ids": ["e1"],
            },
            {
                "id": "d2",
                "label": "fair pay",
                "kind": "demand",
                "interpretation": "A claim about pay.",
                "evidence_ids": ["e2"],
            },
            {
                "id": "d3",
                "label": "bus routes",
                "kind": "demand",
                "interpretation": "A separate claim about buses.",
                "evidence_ids": ["e3"],
            },
            {
                "id": "c1",
                "label": "the people",
                "kind": "collective_identity",
                "interpretation": "A collective subject.",
                "evidence_ids": ["e3"],
            },
        ],
        "relations": [
            {
                "source": "d1",
                "target": "d2",
                "kind": "equivalence",
                "interpretation": "Linked.",
                "evidence_ids": ["e3"],
            },
            {
                "source": "d1",
                "target": "c1",
                "kind": "identifies_with",
                "interpretation": "Repairs construct the people.",
                "evidence_ids": ["e3"],
            },
            {
                "source": "d2",
                "target": "c1",
                "kind": "identifies_with",
                "interpretation": "Fair pay constructs the people.",
                "evidence_ids": ["e3"],
            },
        ],
        "signifier_roles": [],
        "populist_logic": {
            "verdict": "not_supported",
            "explanation": "Nothing asserted.",
            "evidence_ids": ["e3"],
            "people_id": None,
            "frontier_id": None,
            "demand_ids": [],
        },
        "hegemonic_candidate": None,
        "interpretation": "A synthetic reading.",
        "limitations": ["Single synthetic record."],
        "demand_assessments": [
            {
                "demand_id": "d1",
                "role": "popular",
                "satisfaction": "unknown",
                "response_basis": "unknown",
                "claimant": "tenants",
                "addressee": "the council",
                "scope": "local",
                "explanation": "Linked to fair pay.",
                "evidence_ids": ["e1", "e3"],
                "isolation_evidence_ids": [],
                "response_evidence_ids": [],
            },
            {
                "demand_id": "d2",
                "role": "popular",
                "satisfaction": "unknown",
                "response_basis": "unknown",
                "claimant": "care workers",
                "addressee": "the state",
                "scope": "local",
                "explanation": "Linked to repairs.",
                "evidence_ids": ["e2", "e3"],
                "isolation_evidence_ids": [],
                "response_evidence_ids": [],
            },
            {
                "demand_id": "d3",
                "role": "democratic",
                "satisfaction": "partial",
                "response_basis": "reported",
                "claimant": "commuters",
                "addressee": "the city",
                "scope": "local",
                "explanation": "Handled on its own, with a reported partial response.",
                "evidence_ids": ["e3"],
                "isolation_evidence_ids": ["e3"],
                "response_evidence_ids": ["e3"],
            },
        ],
        "symbolic_consolidation_evidence_ids": [],
        "frontier_evidence_ids": [],
    }


def stage2_record():
    from phase2.schema import InputRecord

    payload = {
        "source_id": "synthetic:primary",
        "evidence": [
            {
                "id": "e1",
                "source_id": "synthetic:primary",
                "text": "Tenants need the repairs finished.",
                "locator": "line 1",
                "kind": "source_text",
            },
            {
                "id": "e2",
                "source_id": "synthetic:primary",
                "text": "Care workers need fair pay.",
                "locator": "line 2",
                "kind": "source_text",
            },
            {
                "id": "e3",
                "source_id": "synthetic:primary",
                "text": "Together we demand housing that works for everyone.",
                "locator": "line 3",
                "kind": "source_text",
            },
        ],
    }
    return InputRecord.model_validate(payload)


def test_the_review_projection_keeps_its_isolation_and_response_evidence():
    from analysis.review_projection import StructuredProjection as ReviewProjection
    from phase2 import projection as proj

    projection = ReviewProjection.model_validate(projection_contract_payload())
    document = proj.build_projection_document(
        stage2_record(),
        projection,
        model="synthetic-model",
        project_id="ai26",
        collection_id="ai26",
    )

    assessments = {item["demand_id"]: item for item in document["analysis"]["demand_assessments"]}
    assert assessments["d3"]["isolation_evidence_ids"] == ["e3"]
    assert assessments["d3"]["response_evidence_ids"] == ["e3"]
    assert assessments["d1"]["role"] == "popular"


def test_the_prototype_projection_still_validates():
    from phase2 import projection as proj
    from phase2.projection import _step2

    payload = projection_contract_payload()
    for assessment in payload["demand_assessments"]:
        assessment.pop("isolation_evidence_ids", None)
        assessment.pop("response_evidence_ids", None)
    projection = _step2().StructuredProjection.model_validate(payload)

    document = proj.build_projection_document(
        stage2_record(), projection, model="m", project_id="ai26", collection_id="ai26"
    )

    roles = {item["role"] for item in document["analysis"]["demand_assessments"]}
    assert roles == {"popular", "democratic"}


def test_a_narrative_string_is_not_a_projection():
    from phase2 import projection as proj

    with pytest.raises(TypeError, match="projection"):
        proj.build_projection_document(
            stage2_record(),
            "a narrative, not a projection",
            model="m",
            project_id="ai26",
            collection_id="ai26",
        )


# --- 3. runner integration ----------------------------------------------------------------------

STAGE1_PAYLOAD = {
    "schema_version": "stage1.multimodal/1",
    "analysis": "Approved Stage 1 reading of a synthetic record.",
    "assets": [
        {
            "id": "a1",
            "kind": "transcript",
            "origin": "whisper",
            "status": "available",
            "duration_ms": 1000,
        }
    ],
    "evidence": [
        {
            "id": "e1",
            "asset_id": "a1",
            "kind": "speech",
            "locator": "segment 1",
            "start_ms": 0,
            "end_ms": 1000,
            "timing": "measured",
            "description": "Tenants need the repairs finished.",
        }
    ],
    "observations": [],
    "readings": [],
    "limitations": [],
    "unmapped": [],
}


def projection_for_handoff_record():
    from phase2.projection import _step2

    return _step2().StructuredProjection.model_validate(
        {
            "source_id": "synthetic:primary",
            "nodes": [
                {
                    "id": "s1",
                    "label": "housing for everyone",
                    "kind": "signifier",
                    "interpretation": "A signifier in the claim.",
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


def test_the_runner_writes_a_projection_document_from_a_stage1_payload(tmp_path, capsys):
    from phase2 import run as runner

    stage1 = tmp_path / "stage1.json"
    stage1.write_text(json.dumps(STAGE1_PAYLOAD), encoding="utf-8")
    projection = tmp_path / "projection.json"
    projection.write_text(
        json.dumps(projection_for_handoff_record().model_dump(mode="json")), encoding="utf-8"
    )

    code = runner.main(
        [
            "--stage1",
            str(stage1),
            "--projection",
            str(projection),
            "--source-id",
            "synthetic:primary",
            "--model",
            "synthetic-model",
            "--project-id",
            "ai26",
            "--collection-id",
            "ai26",
            "--dry-run",
        ]
    )

    assert code == 0
    document = json.loads(capsys.readouterr().out)["document"]
    assert document["stage"] == "stage2_step2"
    assert document["evidence_receipt"]["source_evidence_ids"] == ["s1e:e1"]


def test_the_runner_requires_exactly_one_input(tmp_path):
    from phase2 import run as runner

    with pytest.raises(SystemExit):
        runner.main(
            [
                "--model",
                "m",
                "--project-id",
                "ai26",
                "--collection-id",
                "ai26",
                "--dry-run",
            ]
        )


def test_a_projection_needs_the_stage1_record_it_interprets(tmp_path):
    from phase2 import run as runner

    evidence = tmp_path / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "source_id": "synthetic:primary",
                "evidence": [
                    {
                        "id": "e1",
                        "source_id": "synthetic:primary",
                        "text": "A claim.",
                        "locator": "line 1",
                        "kind": "source_text",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    projection = tmp_path / "p.json"
    projection.write_text("{}", encoding="utf-8")

    with pytest.raises(SystemExit):
        runner.main(
            [
                "--evidence",
                str(evidence),
                "--projection",
                str(projection),
                "--model",
                "m",
                "--project-id",
                "ai26",
                "--collection-id",
                "ai26",
                "--dry-run",
            ]
        )
