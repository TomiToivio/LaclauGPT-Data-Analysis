"""Synthetic tests for the Stage 2 discourse-theory proposal (issue #741).

The proposal ships a strict schema plus a referential-integrity validator. The
validator is the only part that can be wrong in a way that silently corrupts a
research claim, so it is tested here with synthetic records. No model is called:
these tests exercise the schema and ``validate_analysis`` only.

Scope note: ``discourse_theory/`` is a TOMI-LOCKED human-owned core. These tests
add coverage around it; they do not change its behaviour or prompts.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

MODULE_PATH = (
    Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("step_1_discourse_theory", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def dt():
    return _load_module()


def _evidence(dt):
    return dt.InputRecord.model_validate(
        {
            "source_id": "synthetic:primary",
            "evidence": [
                {
                    "id": "e1",
                    "source_id": "synthetic:primary",
                    "text": "Workers need shorter hours.",
                    "locator": "transcript 00:01-00:04",
                    "kind": "source_text",
                },
                {
                    "id": "e2",
                    "source_id": "synthetic:primary",
                    "text": "Artists need fair pay.",
                    "locator": "transcript 00:05-00:08",
                    "kind": "source_text",
                },
            ],
        }
    )


def _analysis(dt, **overrides):
    base = dict(
        source_id="synthetic:primary",
        nodes=[
            dt.Candidate(
                id="n1",
                label="shorter hours",
                kind="demand",
                interpretation="a demand",
                evidence_ids=["e1"],
            ),
            dt.Candidate(
                id="n2",
                label="fair pay",
                kind="demand",
                interpretation="a demand",
                evidence_ids=["e2"],
            ),
            dt.Candidate(
                id="n3",
                label="owners",
                kind="opponent",
                interpretation="excluded party",
                evidence_ids=["e1"],
            ),
            dt.Candidate(
                id="s1",
                label="AI for everyone",
                kind="signifier",
                interpretation="the name",
                evidence_ids=["e1"],
            ),
        ],
        relations=[
            dt.Relation(
                source="n1",
                target="n2",
                kind="equivalence",
                interpretation="linked",
                evidence_ids=["e1", "e2"],
            ),
        ],
        signifier_roles=[],
        populist_logic=dt.PopulistLogic(
            verdict="insufficient_evidence",
            explanation="thin",
            evidence_ids=[],
            people_id=None,
            frontier_id=None,
            demand_ids=[],
        ),
        hegemonic_candidate=None,
        interpretation="candidate reading",
        limitations=["single synthetic source"],
    )
    base.update(overrides)
    return dt.DiscourseAnalysis(**base)


def test_input_rejects_duplicate_evidence_ids(dt):
    with pytest.raises(ValueError):
        dt.InputRecord.model_validate(
            {
                "source_id": "s",
                "evidence": [
                    {
                        "id": "e1",
                        "source_id": "s",
                        "text": "a",
                        "locator": "l",
                        "kind": "source_text",
                    },
                    {
                        "id": "e1",
                        "source_id": "s",
                        "text": "b",
                        "locator": "l",
                        "kind": "source_text",
                    },
                ],
            }
        )


def test_input_requires_evidence_from_primary_source(dt):
    with pytest.raises(ValueError):
        dt.InputRecord.model_validate(
            {
                "source_id": "primary",
                "evidence": [
                    {
                        "id": "e1",
                        "source_id": "other",
                        "text": "a",
                        "locator": "l",
                        "kind": "source_text",
                    }
                ],
            }
        )


def test_insufficient_evidence_verdict_is_valid(dt):
    dt.validate_analysis(_evidence(dt), _analysis(dt))


def test_unknown_evidence_id_is_rejected(dt):
    analysis = _analysis(
        dt,
        nodes=[
            dt.Candidate(id="n1", label="x", kind="demand", interpretation="i", evidence_ids=["eX"])
        ],
    )
    with pytest.raises(ValueError, match="Unknown evidence ID"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_dangling_relation_is_rejected(dt):
    analysis = _analysis(
        dt,
        relations=[
            dt.Relation(
                source="n1",
                target="nX",
                kind="equivalence",
                interpretation="i",
                evidence_ids=["e1"],
            )
        ],
    )
    with pytest.raises(ValueError, match="unknown node"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_supported_verdict_needs_people_frontier_and_two_demands(dt):
    """The prompt says 'do not invent a people'; the validator enforces it."""
    analysis = _analysis(
        dt,
        populist_logic=dt.PopulistLogic(
            verdict="supported_candidate",
            explanation="claimed chain",
            evidence_ids=["e1", "e2"],
            people_id=None,
            frontier_id="n3",
            demand_ids=["n1", "n2"],
        ),
    )
    with pytest.raises(ValueError, match="needs people, frontier and demands"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_supported_verdict_requires_a_real_equivalence_relation(dt):
    analysis = _analysis(
        dt,
        relations=[],
        populist_logic=dt.PopulistLogic(
            verdict="supported_candidate",
            explanation="claimed chain",
            evidence_ids=["e1", "e2"],
            people_id="s1",
            frontier_id="n3",
            demand_ids=["n1", "n2"],
        ),
    )
    with pytest.raises(ValueError, match="requires an equivalence relation"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_supported_verdict_passes_when_evidence_is_present(dt):
    analysis = _analysis(
        dt,
        populist_logic=dt.PopulistLogic(
            verdict="supported_candidate",
            explanation="chain exists",
            evidence_ids=["e1", "e2"],
            people_id="s1",
            frontier_id="n3",
            demand_ids=["n1", "n2"],
        ),
    )
    dt.validate_analysis(_evidence(dt), analysis)


def test_signifier_role_requires_a_signifier_node(dt):
    analysis = _analysis(
        dt,
        signifier_roles=[
            dt.SignifierRole(
                node_id="n1",
                role="nodal",
                configuration="synthetic",
                interpretation="i",
                evidence_ids=["e1"],
            )
        ],
    )
    with pytest.raises(ValueError, match="existing signifier node"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_output_source_id_must_match_input(dt):
    analysis = _analysis(dt, source_id="synthetic:other")
    with pytest.raises(ValueError, match="does not match input"):
        dt.validate_analysis(_evidence(dt), analysis)


def test_schema_forbids_extra_fields(dt):
    with pytest.raises(ValueError):
        dt.Evidence(id="e1", source_id="s", text="a", locator="l", kind="source_text", invented="x")
