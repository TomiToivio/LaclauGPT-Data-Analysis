"""AI26 Step 0 relevance gate (issue #597). No network, no model: the transport is faked.

What these tests protect is the gate's *rules*, not the model's judgement:

* the acceptance table's routing (relevant stays analysable, non_relevant becomes a terminal skip
  with the record retained, failures stay pending and are never relabelled);
* retry and resume, including an unreachable Ollama, a malformed answer and a reclassification;
* long documents evaluated in chunks, with a failure in one chunk failing the item;
* the worker's handoff query refusing undecided records when Step 0 is required.

The model's accuracy is a measurement question, documented in `docs/AI26_STEP0_RELEVANCE_GATE.md`;
a test with a fake transport cannot answer it and pretending otherwise would be the bug.
"""

from __future__ import annotations

import io
import json
import urllib.error
from collections.abc import Mapping
from typing import Any

import pytest

from laclaugpt_data_analysis.distributed_worker import ready_handoff_query
from laclaugpt_data_analysis.relevance_gate import (
    CRITERIA,
    RUBRIC_VERSION,
    RelevanceDecision,
    RelevanceGate,
    RelevanceGateError,
    build_state,
    enforce,
    needs_decision,
    summarise,
)


def _answer(label: str, *, confidence: float = 0.9) -> dict[str, Any]:
    probabilities = {
        name: (confidence if name == label else round(1 - confidence, 6)) for name in CRITERIA
    }
    return {
        "model": "d3:4b",
        "answers": {
            "relevance": {
                "type": "choice",
                "choice": label,
                "probabilities": probabilities,
                "confidence": confidence,
            }
        },
        "usage": {"input_tokens": 120, "output_tokens": 0},
    }


class FakeGate(RelevanceGate):
    """A gate whose transport returns scripted answers; everything else is the real code path."""

    def __init__(self, answers: list[Any], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.answers = list(answers)
        self.states: list[dict[str, Any]] = []

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.states.append(payload)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _record(text: str = "AI is super cool!", **overrides: Any) -> dict[str, Any]:
    record = {
        "project_id": "ai26",
        "arena": "grassroots",
        "source_url": "https://example.invalid/post/1",
        "source_native_ids": {"document_id": "p1"},
        "content": {"text": text, "language": "en"},
        "source": {
            "platform": "x",
            "author": "citizen",
            "author_fullname": "A Citizen",
            "created_at": "2026-11-10T10:00:00Z",
            "raw_metadata": {"source_name": "verified-affiliation"},
        },
        "handoff": {"status": "ready", "reason": "source_ready"},
    }
    record.update(overrides)
    return record


ACCEPTANCE = [
    ("ordinary citizen", "AI is super cool!", "relevant"),
    ("ordinary citizen", "AI is pure slop.", "relevant"),
    ("AI critic", "Stop the data centre; it is consuming our town's water.", "relevant"),
    ("Finnish citizen", "Tekoäly vie meiltä työt.", "relevant"),
    ("AI company", "Our new inference model reduces compute costs by 30%.", "relevant"),
    ("Elon Musk", "I endorse this far-right political party.", "relevant"),
    ("Nick Land", "A substantive statement about political ideology.", "relevant"),
    ("Eliezer Yudkowsky", "A substantive electoral opinion.", "relevant"),
    ("AI-related account", "Had a sandwich for lunch.", "non_relevant"),
    ("any account", "", "non_relevant"),
    ("unrelated account", "My football team's match result was 2-1.", "non_relevant"),
    ("unrelated actor", "Local political disagreement about a parking permit.", "non_relevant"),
    ("reply context about AI", "This is disgusting.", "relevant"),
]


@pytest.mark.parametrize(("author", "post", "expected"), ACCEPTANCE)
def test_the_acceptance_table_routes_each_example(author: str, post: str, expected: str) -> None:
    gate = FakeGate([_answer(expected)])
    decision = gate.classify(_record(post, source={**_record()["source"], "author": author}))

    assert decision.status == "decided"
    assert decision.label == expected
    handoff = enforce(_record(post), decision)
    if expected == "non_relevant":
        assert handoff["status"] == "excluded"
        assert handoff["reason"] == "step0_non_relevant"
    else:
        assert handoff["status"] == "ready"


def test_a_non_relevant_decision_keeps_the_record_and_its_evidence() -> None:
    record = _record("Had a sandwich for lunch.")
    decision = FakeGate([_answer("non_relevant", confidence=0.97)]).classify(record)

    stored = decision.to_document()
    assert stored["label"] == "non_relevant"
    assert stored["probabilities"]["non_relevant"] == pytest.approx(0.97, abs=1e-6)
    assert stored["status"] == "decided"
    assert stored["rubric_version"] == RUBRIC_VERSION
    assert stored["model"] == "d3:4b"
    # The block says what it is: model output, not validated truth.
    assert "not validated confidence" in stored["note"]
    # Nothing in the decision deletes or rewrites the record.
    assert record["content"]["text"] == "Had a sandwich for lunch."


def test_an_unreachable_ollama_is_a_failure_not_an_exclusion() -> None:
    gate = FakeGate([RelevanceGateError("Ollama unreachable at http://127.0.0.1:11434")])
    decision = gate.classify(_record())

    assert decision.status == "failed"
    assert decision.label == ""
    assert decision.is_decided is False
    handoff = enforce(_record(), decision)
    # Neither admitted nor excluded: it stays out of analysis and stays retryable.
    assert handoff.get("status") == "ready"
    assert handoff["step0"] == "pending"


def test_a_malformed_answer_fails_the_item() -> None:
    gate = FakeGate([{"model": "d3:4b", "answers": {}}])
    decision = gate.classify(_record())
    assert decision.status == "failed"
    assert "no answer" in decision.error


def test_a_label_outside_the_rubric_fails_the_item() -> None:
    broken = _answer("relevant")
    broken["answers"]["relevance"]["choice"] = "maybe"
    decision = FakeGate([broken]).classify(_record())
    assert decision.status == "failed"
    assert "not one of the rubric labels" in decision.error


def test_a_failed_decision_is_retried_on_the_next_run() -> None:
    failed = RelevanceDecision(
        label="", probabilities={}, confidence=0.0, status="failed", error="timeout"
    )
    assert needs_decision({"relevance": failed.to_document()}) is True
    decided = RelevanceDecision(
        label="relevant", probabilities={"relevant": 0.9}, confidence=0.9, status="decided"
    )
    assert needs_decision({"relevance": decided.to_document()}) is False


def test_a_new_rubric_version_makes_the_old_decision_reclassifiable() -> None:
    old = RelevanceDecision(
        label="non_relevant",
        probabilities={"non_relevant": 0.8},
        confidence=0.8,
        status="decided",
        rubric_version="ai26-step0-v0",
    )
    assert needs_decision({"relevance": old.to_document()}) is True


def test_reclassification_lifts_only_a_step0_exclusion() -> None:
    relevant = RelevanceDecision(
        label="relevant", probabilities={"relevant": 0.9}, confidence=0.9, status="decided"
    )
    lifted = enforce({"handoff": {"status": "excluded", "reason": "step0_non_relevant"}}, relevant)
    assert lifted["status"] == "ready"

    untouched = enforce(
        {"handoff": {"status": "excluded", "reason": "before_publication_date_floor"}}, relevant
    )
    assert untouched["status"] == "excluded"
    assert untouched["reason"] == "before_publication_date_floor"


def test_a_long_document_is_evaluated_in_chunks() -> None:
    gate = FakeGate([_answer("non_relevant"), _answer("relevant")], chunk_chars=50)
    decision = gate.classify(_record("x" * 120))

    assert decision.label == "relevant"  # any qualifying chunk qualifies the document
    assert len(decision.chunks) == 2
    assert len(gate.states) == 2
    assert any("chunk" in str(state.get("state", {})) for state in gate.states)


def test_a_failure_in_one_chunk_fails_the_item_rather_than_labelling_it() -> None:
    # The first chunk is genuinely non-relevant, the second cannot be read: the item is undecided,
    # not excluded — otherwise an outage would decide the label.
    gate = FakeGate([_answer("non_relevant"), RelevanceGateError("HTTP 500")], chunk_chars=50)
    decision = gate.classify(_record("x" * 120))
    assert decision.status == "failed"
    assert len(decision.chunks) == 1  # the chunk that was read, kept as evidence of the attempt


def test_a_qualifying_chunk_stops_the_evaluation() -> None:
    # "Include if any chunk qualifies": once a chunk is relevant the answer cannot change, so the
    # remaining chunks are not sent (and their cost is not paid).
    gate = FakeGate([_answer("relevant")], chunk_chars=50)
    decision = gate.classify(_record("x" * 200))
    assert decision.label == "relevant"
    assert len(gate.states) == 1


def test_the_state_carries_trusted_provenance_not_username_guessing() -> None:
    state = build_state(_record("Tekoäly vie meiltä työt."))
    assert state["author"] == "citizen"
    assert state["author_affiliation"] == "verified-affiliation"
    assert state["language"] == "en"
    assert "ai_associated_actor" not in state  # absent metadata stays absent, not "false"


def test_an_over_long_field_keeps_both_ends() -> None:
    state = build_state(_record("A" * 500 + "B" * 500), max_chars=200)
    assert state["text"].startswith("A")
    assert state["text"].endswith("B")
    assert "trimmed" in state["text"]


def test_the_summary_counts_decisions_without_inventing_timings() -> None:
    decisions = [
        RelevanceDecision(label="relevant", probabilities={"relevant": 0.9}, confidence=0.9),
        RelevanceDecision(
            label="non_relevant", probabilities={"non_relevant": 0.7}, confidence=0.7
        ),
        RelevanceDecision(label="", probabilities={}, confidence=0.0, status="failed"),
    ]
    summary = summarise(decisions)
    assert summary["decided"] == 2
    assert summary["relevant"] == 1
    assert summary["non_relevant"] == 1
    assert summary["failed"] == 1


def test_the_worker_query_admits_undecided_items_for_inline_gate() -> None:
    off = ready_handoff_query(project_id="ai26")
    on = ready_handoff_query(project_id="ai26", step0_required=True)

    assert "relevance.label" not in off
    assert on == off  # undecided records must reach the inline gate
    # Everything else about the handoff contract is unchanged.
    assert on["handoff.status"] == "ready"
    assert on["project_id"] == "ai26"


def test_the_rubric_is_high_recall_by_construction() -> None:
    # The criteria text states the inclusion rule the study needs; a silent edit here would change
    # every future label, which is why the version is asserted next to it.
    assert "any actor" in CRITERIA["relevant"]
    assert "AI-related" in CRITERIA["relevant"]
    assert "spam" in CRITERIA["non_relevant"]
    assert RUBRIC_VERSION == "ai26-step0-v1"


def test_a_choice_that_contradicts_its_probabilities_is_flagged() -> None:
    contradictory = _answer("relevant", confidence=0.03)
    decision = FakeGate([contradictory]).classify(_record())

    assert decision.status == "decided"
    assert decision.label == "relevant"
    assert decision.consistent is False
    assert decision.needs_review is True
    stored = decision.to_document()
    assert stored["consistent"] is False
    assert stored["needs_review"] is True


def test_a_confident_agreeing_answer_needs_no_review() -> None:
    decision = FakeGate([_answer("relevant", confidence=0.93)]).classify(_record())
    assert decision.consistent is True
    assert decision.needs_review is False


def test_the_gate_refuses_to_start_when_the_model_is_absent() -> None:
    status = _gate_with({"models": []}).preflight()

    assert status.available is False
    assert status.reason == "model_not_catalogued"
    with pytest.raises(RelevanceGateError, match="required but unavailable"):
        _gate_with({"models": []}).ensure_available()


def test_the_gate_refuses_when_the_gateway_does_not_expose_systemone() -> None:
    error = urllib.error.HTTPError(
        "http://example.invalid/v1/systemone", 404, "Not Found", None, io.BytesIO(b"")
    )
    status = _gate_with(_catalogued(), endpoint_error=error).preflight()

    assert status.available is False
    assert status.model_digest.startswith("2c571f91caf6")
    assert status.reason == "endpoint_missing"


def test_the_gate_accepts_a_catalogued_model_and_an_endpoint_that_rejects_the_probe() -> None:
    # 400 means the endpoint exists and rejected the empty probe, not that it is absent.
    error = urllib.error.HTTPError(
        "http://example.invalid/v1/systemone", 400, "Bad Request", None, io.BytesIO(b"")
    )
    status = _gate_with(_catalogued(), endpoint_error=error).preflight()

    assert status.available is True
    assert status.reason == "available"
    assert status.model_digest.startswith("2c571f91caf6")


def test_an_unreachable_host_is_not_reported_as_available() -> None:
    error = urllib.error.URLError("connection refused")
    status = _gate_with({"models": []}, tags_error=error).preflight()

    assert status.available is False
    assert status.reason == "unreachable"


class _Response:
    def __init__(self, payload: Mapping[str, Any] | str) -> None:
        self._data = (
            payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode()
        )

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class _Opener:
    def __init__(self, tags: Mapping[str, Any], *, tags_error=None, endpoint_error=None) -> None:
        self.tags = tags
        self.tags_error = tags_error
        self.endpoint_error = endpoint_error

    def __call__(self, request, timeout=None):
        if request.full_url.endswith("/api/tags"):
            if self.tags_error:
                raise self.tags_error
            return _Response(self.tags)
        if self.endpoint_error:
            raise self.endpoint_error
        return _Response({})


def _catalogued() -> Mapping[str, Any]:
    return {
        "models": [
            {
                "name": "d3:4b",
                "digest": "2c571f91caf64c47b6ca6bd3adc1daa07dbb84ead8e9489758498cc7e11e533d",
            }
        ]
    }


def _gate_with(tags, *, tags_error=None, endpoint_error=None) -> RelevanceGate:
    return RelevanceGate(
        host="http://example.invalid",
        opener=_Opener(tags, tags_error=tags_error, endpoint_error=endpoint_error),
    )
