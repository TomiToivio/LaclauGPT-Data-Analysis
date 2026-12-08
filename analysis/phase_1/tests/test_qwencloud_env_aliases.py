"""The canonical Qwen Cloud variable names must configure the endpoint on their own (#240).

Measured 2026-12-08: a canary invoked as a bare `analysis/run.py` with only
`LACLAUGPT_QWENCLOUD_BASE_URL` and `LACLAUGPT_QWENCLOUD_API_KEY` set resolved to the
localhost default and failed every item with "Connection refused". The wrapper
(`scripts/run_ai26_noopunk_analysis.sh`) mapped the names, the adapter did not, so the
same configuration worked through one entry point and silently not through the other.
"""

import io
import json

import pytest
from analysis.phase_1.social_semiotics.inference import (
    DEFAULT_BASE_URL,
    endpoint_analyze_from_env,
    endpoint_identity_from_env,
)

ALIASES = (
    "LACLAUGPT_VIDEO_BASE_URL",
    "LACLAUGPT_LLM_BASE_URL",
    "LACLAUGPT_VIDEO_MODEL",
    "LACLAUGPT_LLM_MODEL",
    "LACLAUGPT_VIDEO_API_KEY",
    "LACLAUGPT_LLM_API_KEY",
    "DASHSCOPE_BASE_URL",
    "DASHSCOPE_MODEL",
    "DASHSCOPE_API_KEY",
)


@pytest.fixture
def only_qwencloud(monkeypatch):
    for name in ALIASES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LACLAUGPT_QWENCLOUD_BASE_URL", "https://qwen.example/v1")
    monkeypatch.setenv("LACLAUGPT_QWENCLOUD_API_KEY", "not-a-real-key")
    monkeypatch.setenv("LACLAUGPT_QWENCLOUD_MODEL", "qwen3.8-flash")


def test_identity_resolves_the_qwencloud_names(only_qwencloud):
    assert endpoint_identity_from_env() == ("https://qwen.example/v1", "qwen3.8-flash")


def test_explicit_deployment_variable_still_wins(only_qwencloud, monkeypatch):
    monkeypatch.setenv("LACLAUGPT_LLM_BASE_URL", "https://override.example/v1")
    assert endpoint_identity_from_env()[0] == "https://override.example/v1"


def test_call_uses_the_qwencloud_endpoint_and_key(only_qwencloud, monkeypatch):
    seen = {}
    reply = {"choices": [{"message": {"content": "observed"}, "finish_reason": "stop"}]}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(
        "analysis.phase_1.social_semiotics.inference.urlopen", fake_urlopen
    )
    assert endpoint_analyze_from_env()("prompt", "source text") == "observed"
    assert seen["url"] == "https://qwen.example/v1/chat/completions"
    assert seen["auth"] == "Bearer not-a-real-key"


def test_localhost_default_is_untouched_without_any_provider(monkeypatch):
    for name in (*ALIASES, "LACLAUGPT_QWENCLOUD_BASE_URL", "LACLAUGPT_QWENCLOUD_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert endpoint_identity_from_env()[0] == DEFAULT_BASE_URL
