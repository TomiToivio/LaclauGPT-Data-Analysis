"""QwenCloud's transient multimodal 400 is retried (#1044).

Measured on NooPunk, 1–2 January 2027: every AI26 phase-1 run that carried a media-bearing item failed step
`multimodal_analysis` with `RuntimeError: Model endpoint failed: HTTP 400 Bad Request`. The response body —
which the adapter deliberately does not put in its message — was

    {"error": {"code": "invalid_parameter_error", "message": "Download multimodal file timed out"}}

and an immediate retry of the same request succeeded. The tests below pin the retry, its bounds, and the
fact that other HTTP errors are still reported at once.
"""

from __future__ import annotations

import io
import json
import sys
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics import inference  # noqa: E402

TRANSIENT_BODY = b'{"error": {"code": "invalid_parameter_error", "message": "Download multimodal file timed out"}}'
OK = {"choices": [{"message": {"content": "An analysis."}, "finish_reason": "stop"}]}


def http_error(code: int, body: bytes) -> HTTPError:
    return HTTPError(
        "http://x/v1/chat/completions",
        code,
        "Bad Request" if code == 400 else "Unauthorized",
        Message(),
        io.BytesIO(body),
    )


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


def serve(monkeypatch, sequence):
    """Replace `urlopen` and `time.sleep`; return the call list and the sleep list."""
    calls: list[int] = []
    sleeps: list[float] = []
    items = iter(sequence)

    def fake_urlopen(request, timeout=None):  # noqa: ARG001
        calls.append(1)
        item = next(items)
        if callable(item):
            item = item()
        if isinstance(item, Exception):
            raise item
        return Response(json.dumps(item).encode())

    monkeypatch.setattr(inference, "urlopen", fake_urlopen)
    monkeypatch.setattr(inference.time, "sleep", sleeps.append)
    return calls, sleeps


def call():
    return inference.analyze_endpoint(
        "prompt", "evidence", base_url="http://127.0.0.1:9/v1", model="qwen3.8-flash"
    )


def test_a_transient_400_is_retried_and_succeeds(monkeypatch):
    calls, sleeps = serve(
        monkeypatch, [http_error(400, TRANSIENT_BODY), http_error(400, TRANSIENT_BODY), OK]
    )
    assert call() == "An analysis."
    assert len(calls) == 3
    assert sleeps == [1.5, 4.0]


def test_a_transient_400_that_persists_raises_after_three_attempts(monkeypatch):
    calls, sleeps = serve(monkeypatch, [lambda: http_error(400, TRANSIENT_BODY)] * 4)
    with pytest.raises(RuntimeError, match=r"HTTP 400 Bad Request"):
        call()
    assert len(calls) == 3
    assert sleeps == [1.5, 4.0]


def test_another_400_is_not_retried(monkeypatch):
    calls, sleeps = serve(
        monkeypatch, [http_error(400, b'{"error": {"message": "something else"}}'), OK]
    )
    with pytest.raises(RuntimeError, match=r"HTTP 400 Bad Request"):
        call()
    assert len(calls) == 1
    assert sleeps == []


def test_a_401_is_not_retried(monkeypatch):
    calls, sleeps = serve(monkeypatch, [http_error(401, b""), OK])
    with pytest.raises(RuntimeError, match=r"HTTP 401 Unauthorized"):
        call()
    assert len(calls) == 1
    assert sleeps == []
