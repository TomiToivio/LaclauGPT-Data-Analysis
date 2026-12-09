"""Synthetic acceptance tests for the review-only Stage 2 contract v2 (#782).

No model is called. The locked core is imported read-only; these tests exercise only the new
contract, memo-span checks and graph projections.
"""

from __future__ import annotations

import pytest
from phase2.contract_v2 import (
    Claim,
    MemoProjection,
    canonical_triples,
    memo_digest,
    merge_falkordb,
    project_to_falkordb,
    render_system_prompt,
    validate_memo_projection,
)
from phase2.schema import Candidate, DiscourseAnalysis, InputRecord, PopulistLogic, Relation


def _record() -> InputRecord:
    return InputRecord.model_validate(
        {
            "source_id": "synthetic:primary",
            "evidence": [
                {
                    "id": "e1",
                    "source_id": "synthetic:primary",
                    "text": "Workers need shorter hours.",
                    "locator": "00:01-00:04",
                    "kind": "source_text",
                },
                {
                    "id": "e2",
                    "source_id": "synthetic:primary",
                    "text": "Artists need fair pay.",
                    "locator": "00:05-00:08",
                    "kind": "source_text",
                },
                {
                    "id": "e3",
                    "source_id": "synthetic:primary",
                    "text": "A background note.",
                    "locator": "context:1",
                    "kind": "context",
                },
            ],
        }
    )


def _analysis(*, people_id: str = "n3", demand_ids: list[str] | None = None) -> DiscourseAnalysis:
    nodes = [
        Candidate(
            id="n1",
            label="shorter hours",
            kind="demand",
            interpretation="a demand",
            evidence_ids=["e1"],
        ),
        Candidate(
            id="n2",
            label="fair pay",
            kind="demand",
            interpretation="a demand",
            evidence_ids=["e2"],
        ),
        Candidate(
            id="n3",
            label="workers and artists",
            kind="collective_identity",
            interpretation="the people",
            evidence_ids=["e1", "e2"],
        ),
        Candidate(
            id="n4",
            label="owners",
            kind="opponent",
            interpretation="the frontier's other side",
            evidence_ids=["e2"],
        ),
        Candidate(
            id="n5",
            label="housing",
            kind="demand",
            interpretation="an unlinked demand",
            evidence_ids=["e1"],
        ),
    ]
    relations = [
        Relation(
            source="n1",
            target="n2",
            kind="equivalence",
            interpretation="linked through a shared obstruction",
            evidence_ids=["e1", "e2"],
        )
    ]
    return DiscourseAnalysis(
        source_id="synthetic:primary",
        nodes=nodes,
        relations=relations,
        signifier_roles=[],
        populist_logic=PopulistLogic(
            verdict="supported_candidate",
            explanation="two linked demands around a frontier",
            evidence_ids=["e1", "e2"],
            people_id=people_id,
            frontier_id="n4",
            demand_ids=demand_ids or ["n1", "n2"],
        ),
        hegemonic_candidate=None,
        interpretation="a candidate reading",
        limitations=["synthetic case"],
    )


def _memo() -> tuple[str, str]:
    memo = "Workers need shorter hours and artists need fair pay. The source is thin."
    return memo, memo.split(".")[0] + "."


def _projection(**claim_overrides) -> MemoProjection:
    memo, first_sentence = _memo()
    claim_data = {
        "id": "C1",
        "text": "Workers and artists are linked through a shared obstruction.",
        "kind": "positive_assertion",
        "evidence_ids": ["e1", "e2"],
        "subject_id": "n1",
        "object_id": "n2",
        "relation_kind": "equivalence",
        "memo_char_start": 0,
        "memo_char_end": len(first_sentence),
        "memo_span": first_sentence,
    }
    claim_data.update(claim_overrides)
    claim = Claim(**claim_data)
    return MemoProjection(
        analysis=_analysis(),
        claims=[claim],
        frozen_memo=memo,
        memo_sha256=memo_digest(memo),
    )


def test_prompt_is_project_neutral():
    rendered = render_system_prompt("A comparative study of public claims")
    assert "A comparative study of public claims" in rendered
    assert "AI26" not in rendered
    assert "EP24" not in rendered


def test_prompt_rejects_empty_project():
    with pytest.raises(ValueError, match="project_description"):
        render_system_prompt("   ")


def test_valid_memo_projection_passes():
    validate_memo_projection(_record(), _projection())


def test_unknown_evidence_is_rejected():
    with pytest.raises(ValueError, match="unknown evidence"):
        validate_memo_projection(_record(), _projection(evidence_ids=["eX"]))


def test_context_cannot_discharge_positive_evidence():
    with pytest.raises(ValueError, match="context cannot discharge"):
        validate_memo_projection(_record(), _projection(evidence_ids=["e3"]))


def test_people_id_must_be_collective_identity():
    projection = _projection()
    projection.analysis.populist_logic.people_id = "n1"
    with pytest.raises(ValueError, match="collective_identity"):
        validate_memo_projection(_record(), projection)


def test_supported_populist_needs_one_equivalence_chain():
    projection = _projection()
    projection.analysis.populist_logic.demand_ids = ["n1", "n2", "n5"]
    with pytest.raises(ValueError, match="one equivalence chain"):
        validate_memo_projection(_record(), projection)


def test_memo_span_must_match_offsets():
    projection = _projection()
    projection.claims[0].memo_char_end = 5
    with pytest.raises(ValueError, match="memo span"):
        validate_memo_projection(_record(), projection)


def test_dangling_relation_is_rejected():
    projection = _projection()
    projection.analysis.relations[0].target = "nX"
    with pytest.raises(ValueError, match="unknown node"):
        validate_memo_projection(_record(), projection)


def test_falkordb_and_rdf_projections_are_equivalent():
    projection = _projection()
    falkor = canonical_triples(projection, run_id="run-1", style="falkordb")
    rdf = canonical_triples(projection, run_id="run-1", style="rdf")

    # Equality alone is satisfied by two empty sets, so the comparison has to prove it had content.
    assert falkor and rdf, "both projections are empty: this test would pass while proving nothing"
    assert len(falkor) >= 10, (
        f"projection carries only {len(falkor)} triples; the fixture should be richer"
    )
    assert ("claim:run-1:C1", "dt:supportedBy", "evidence:e1") in falkor
    assert ("run:run-1", "dt:about", f"record:{projection.analysis.source_id}") in falkor
    assert falkor == rdf


def test_replay_is_idempotent():
    projection = _projection()
    first = project_to_falkordb(projection, run_id="run-1")
    replay = project_to_falkordb(projection, run_id="run-1")
    merged = merge_falkordb(first, replay)
    assert len(merged["nodes"]) == len(first["nodes"])
    assert len(merged["edges"]) == len(first["edges"])
    claim_nodes = [node for node in merged["nodes"] if node["kind"] == "Claim"]
    assert len(claim_nodes) == len(projection.claims)
    # A second replay after a simulated outage must not add a second claim.
    assert merge_falkordb(merged, replay) == merged
