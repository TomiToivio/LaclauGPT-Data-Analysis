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
