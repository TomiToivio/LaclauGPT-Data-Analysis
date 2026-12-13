"""A load stub is a scheduler refusal, not a blank answer (issue #885).

On 2026-12-11 Ollama answered HTTP 200 with ``message.content == ""`` and
``done_reason == "load"`` for every call in an AI26 cycle on a shared instance: the
configured model was never resident, so no token was ever produced. The adapter classified
that as a normal blank answer, spent ten documents' retry budget, and the cycle reported a
generic worker failure with ``provider_unavailable: 0`` — the opposite of what an operator
needs to see.

The whole corpus never generated anything, so this is a property of the provider's
scheduler. These tests pin the classification and keep the #372 blank-answer ladder intact
for every other blank shape.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.distributed_worker import is_infrastructure_failure
from laclaugpt_data_analysis.llm.base import (
    ChatRequest,
    LLMEmptyResponseError,
    LLMNotScheduledError,
)
from laclaugpt_data_analysis.provider_capacity import (
    CAPACITY_OUTCOME,
    capacity_reason,
    is_capacity_unavailable,
)


def _reply(content: str, finish_reason: str = "stop") -> dict:
    return {"message": {"content": content}, "done": True, "done_reason": finish_reason}


def _provider_with(monkeypatch, replies):
    """An OllamaProvider whose client returns `replies` in order and records calls."""
    from laclaugpt_data_analysis.llm import ollama as ollama_module

    calls: list[dict] = []
    queue = iter(replies)

    class FakeClient:
        def chat(self, **kwargs):
            calls.append(kwargs)
            return next(queue)

    monkeypatch.setattr(ollama_module, "resolve_endpoint", lambda model: ("local", model))
    monkeypatch.setattr(ollama_module, "_client", lambda host=None: FakeClient())
    monkeypatch.setattr(ollama_module, "model_digest", lambda model: "")
    return ollama_module.OllamaProvider(), calls


def test_load_stub_raises_not_scheduled_and_does_not_spend_retries(monkeypatch) -> None:
    """The model never ran, so waiting again changes nothing: fail on the first stub."""
    monkeypatch.setenv("LACLAUGPT_EMPTY_RESPONSE_RETRIES", "3")
    provider, calls = _provider_with(monkeypatch, [_reply("", finish_reason="load")])

    with pytest.raises(LLMNotScheduledError, match="model not scheduled"):
        provider.chat(ChatRequest(model="test-model", system="s", user="u"))

    assert len(calls) == 1


def test_not_scheduled_is_a_capacity_condition_not_a_document_failure(monkeypatch) -> None:
    monkeypatch.setenv("LACLAUGPT_EMPTY_RESPONSE_RETRIES", "2")
    provider, _ = _provider_with(monkeypatch, [_reply("", finish_reason="load")])

    with pytest.raises(LLMNotScheduledError) as caught:
        provider.chat(ChatRequest(model="test-model", system="s", user="u"))

    exc = caught.value
    assert is_capacity_unavailable(exc) is True
    assert is_infrastructure_failure(exc) is True
    assert capacity_reason(exc) == "model_not_scheduled"
    assert CAPACITY_OUTCOME == "provider_unavailable"


def test_blank_answer_without_a_load_reason_keeps_the_empty_error(monkeypatch) -> None:
    """Regression guard for #372: only the load stub is reclassified."""
    monkeypatch.setenv("LACLAUGPT_EMPTY_RESPONSE_RETRIES", "1")
    provider, calls = _provider_with(monkeypatch, [_reply(""), _reply("")])

    with pytest.raises(LLMEmptyResponseError, match="after 2 attempt"):
        provider.chat(ChatRequest(model="test-model", system="s", user="u"))

    assert len(calls) == 2
    assert is_capacity_unavailable(LLMEmptyResponseError("empty")) is False


def test_a_load_stub_never_masks_a_real_answer(monkeypatch) -> None:
    """The stub is only the empty shape: a completed answer with done_reason=load is content."""
    monkeypatch.setenv("LACLAUGPT_EMPTY_RESPONSE_RETRIES", "0")
    provider, calls = _provider_with(monkeypatch, [_reply("A real description.", "load")])

    response = provider.chat(ChatRequest(model="test-model", system="s", user="u"))

    assert response.content == "A real description."
    assert len(calls) == 1
