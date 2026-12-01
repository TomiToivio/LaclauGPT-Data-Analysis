"""An endpoint failure must name its own cause (#675).

Every branch here was reached for real while trying to run phase 1 against a local gateway, and each gave the
operator nothing to act on:

* an HTTP error became `RuntimeError: Model endpoint failed: HTTPError` — no status, so a 401 (wrong key), a
  404 (wrong path) and a 500 (model crashed) were indistinguishable;
* a gateway that answered **200 in Ollama's native shape** (`message`, `done`) became `KeyError`, which sends
  the reader to the response parser instead of to the endpoint;
* a thinking model that spent the whole token budget on reasoning returned an empty `content`, which the
  pipeline reported as a truncated response without saying that max_tokens was the lever.

These tests pin the sentences, because the sentences are the fix.
"""

from __future__ import annotations

import io
import json
import sys
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics import inference  # noqa: E402


def call(monkeypatch, *, body=None, raises=None):
    """Run `analyze_endpoint` with `urlopen` replaced."""

    class Response(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc) -> None:
            return None

    def fake_urlopen(request, timeout=None):  # noqa: ARG001
        if raises is not None:
            raise raises
        return Response(json.dumps(body).encode())

    monkeypatch.setattr(inference, "urlopen", fake_urlopen)
    return inference.analyze_endpoint(
        "prompt", "evidence", base_url="http://127.0.0.1:9/v1", model="a-model"
    )


def test_an_http_error_reports_its_status_and_reason(monkeypatch):
    error = HTTPError(
        "http://x/v1/chat/completions", 401, "Unauthorized", Message(), io.BytesIO(b"")
    )
    with pytest.raises(RuntimeError, match=r"HTTP 401 Unauthorized"):
        call(monkeypatch, raises=error)


def test_a_connection_error_reports_the_host_not_just_its_class(monkeypatch):
    with pytest.raises(RuntimeError, match=r"URLError: .*refused|URLError: \[Errno"):
        call(monkeypatch, raises=URLError(OSError(111, "Connection refused")))


def test_an_ollama_shaped_200_is_diagnosed_as_the_wrong_endpoint(monkeypatch):
    """The real reply: `{"message": {...}, "done": true}` with no `choices`."""
    with pytest.raises(RuntimeError, match=r"no `choices`.*Ollama"):
        call(
            monkeypatch,
            body={"model": "m", "message": {"role": "assistant", "content": "hi"}, "done": True},
        )


def test_a_truncated_thinking_response_says_what_the_lever_is(monkeypatch):
    body = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    with pytest.raises(ValueError, match=r"max_tokens"):
        call(monkeypatch, body=body)


def test_an_empty_answer_names_the_finish_reason(monkeypatch):
    body = {"choices": [{"message": {"content": "   "}, "finish_reason": "stop"}]}
    with pytest.raises(ValueError, match=r"empty answer \(finish_reason='stop'\)"):
        call(monkeypatch, body=body)


def test_a_normal_answer_is_returned_unchanged(monkeypatch):
    body = {"choices": [{"message": {"content": "An analysis."}, "finish_reason": "stop"}]}
    assert call(monkeypatch, body=body) == "An analysis."
