from types import SimpleNamespace
from unittest.mock import patch

import pytest

from laclaugpt_data_analysis.ai26_relevance import classify, decision_key
from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.llm.base import TransientProviderError
from laclaugpt_data_analysis.llm.decision import OllamaDecisionProvider


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("AI is super cool!", "relevant"),
        ("AI is pure slop.", "relevant"),
        ("Tekoäly vie meiltä työt.", "relevant"),
        ("I endorse this political party.", "relevant"),
        ("Had a sandwich for lunch.", "non_relevant"),
        ("", "non_relevant"),
    ],
)
def test_classification_retains_decision_and_prompt(text, label):
    record = CanonicalRecord(source_url="https://example.org/post", content={"text": text})

    class Fake:
        def choose(self, state, instructions):
            assert text in state
            assert "Nick Land" in instructions
            return {"label": label, "probabilities": {"relevant": 0.5, "non_relevant": 0.5}}

    result = classify(record, Fake())
    assert result["label"] == label
    assert result["model"] == "d3:4b"
    assert result["prompt_sha256"]
    assert result["chunks"][0]["state_sha256"]


def test_late_relevant_chunk_is_not_dropped():
    record = CanonicalRecord(
        source_url="https://example.org/post", content={"text": "x" * 1500 + "AI"}
    )

    class Fake:
        def choose(self, state, instructions):
            label = "relevant" if state.endswith("AI") else "non_relevant"
            return {"label": label, "probabilities": {}}

    assert classify(record, Fake())["label"] == "relevant"


def test_bad_provider_reply_is_retryable():
    provider = OllamaDecisionProvider()
    with patch("laclaugpt_data_analysis.llm.decision.urlopen", side_effect=OSError):
        with pytest.raises(TransientProviderError):
            provider.choose("test", "test")


def test_decision_identity_is_revision_scoped():
    first = decision_key(SimpleNamespace(project_id="ai26", idempotency_key="v1"))
    second = decision_key(SimpleNamespace(project_id="ai26", idempotency_key="v2"))
    assert first != second


@pytest.mark.parametrize(
    "enabled,label,expected",
    [
        (False, "non_relevant", {"analyzed": True}),
        (True, "non_relevant", {"step_0_skipped": True}),
        (True, "relevant", {"analyzed": True}),
    ],
)
def test_worker_opt_in(monkeypatch, enabled, label, expected):
    from unittest.mock import Mock

    from laclaugpt_data_analysis import distributed_worker as worker
    from laclaugpt_data_analysis.canonical_pipeline import PipelineContext
    from laclaugpt_data_analysis.distributed_worker import handler as worker_handler

    handler = object.__new__(worker.AI26Handler)
    ledger = Mock()
    ledger.decide.return_value = {"label": label}
    handler.handoff = SimpleNamespace(
        resolve=lambda ref: CanonicalRecord(source_url=ref),
        relevance=ledger,
        step0_required=enabled,
    )
    handler.context = PipelineContext()
    handler.stager = None
    handler.provider = object()
    handler.codebook = SimpleNamespace(entries=[])
    decision_provider = Mock()
    monkeypatch.setattr(worker_handler, "OllamaDecisionProvider", decision_provider)
    monkeypatch.setenv("LACLAUGPT_STEP0_HOST", "http://127.0.0.1:11435")
    monkeypatch.setattr(
        worker_handler,
        "run_canonical_pipeline",
        lambda *a, **kw: SimpleNamespace(model_dump=lambda **_: {"analyzed": True}),
    )
    # The worker now routes by run namespace (#650): a pilot run must not mix with a normal one,
    # so its task carries a run_id. This test is about the relevance gate, and its record belongs
    # to an ordinary run.
    task = SimpleNamespace(record_ref="https://example.org/item", run_id="ai26-20261201T120000Z")
    assert handler(task) == expected
    assert ledger.decide.call_count == int(enabled)
    assert decision_provider.call_count == int(enabled)
    if enabled:
        decision_provider.assert_called_once_with("http://127.0.0.1:11435")


def test_review_flag_preserves_model_choice():
    record = CanonicalRecord(source_url="https://example.org/post", content={"text": "AI"})
    provider = SimpleNamespace(
        choose=lambda *_: {
            "label": "relevant",
            "probabilities": {"relevant": 0.4, "non_relevant": 0.6},
        }
    )
    decision = classify(record, provider)
    assert decision["label"] == "relevant"
    assert decision["confidence"] == 0.4
    assert not decision["consistent"]
    assert decision["needs_review"]
