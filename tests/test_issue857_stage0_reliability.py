"""#857: Stage 0 must classify its own failures, retry model output once, and never leak text.

All tests are synthetic. No network call is made: ``_post`` is monkeypatched, and the endpoint tests assert that
``requests.post`` is never reached.
"""

from __future__ import annotations

import json

import pytest

from laclaugpt_data_analysis.stage0 import ai26_screen
from laclaugpt_data_analysis.stage0.contract import LanguageRecord, Stage0Config

ENTRIES = [
    {"kind": "signifier", "label": "artificial intelligence", "terms": ["artificial intelligence"]},
]

TEXT = "The government published a strategy on artificial intelligence today."


class _Prompt:
    text = "screen this"

    def provenance(self):
        return {"prompt_id": "stage0.relevance", "prompt_sha256": "deadbeef"}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(ai26_screen, "load_prompt", lambda _: _Prompt())
    monkeypatch.delenv(ai26_screen.ENDPOINT_ENV, raising=False)


def _reply(content: str, finish: str = "stop"):
    calls = []

    def post(_endpoint, _prompt, _payload):
        calls.append(_endpoint)
        return content, len(content), finish

    return post, calls


def test_unparseable_response_is_classified_and_retried_once(monkeypatch):
    post, calls = _reply("not json at all")
    monkeypatch.setattr(ai26_screen, "_post", post)

    with pytest.raises(ai26_screen.ModelResponseError):
        ai26_screen.screen(TEXT, "en", ENTRIES)

    assert len(calls) == 2, "model output failures must be retried exactly once"


def test_schema_failure_is_distinct_from_unparseable(monkeypatch):
    post, _ = _reply(json.dumps({"nothing": "useful"}))
    monkeypatch.setattr(ai26_screen, "_post", post)

    with pytest.raises(ai26_screen.ModelSchemaError) as info:
        ai26_screen.screen(TEXT, "en", ENTRIES)
    assert info.value.code == "model_schema_invalid"


def test_evidence_absent_from_text_is_its_own_failure(monkeypatch):
    post, _ = _reply(
        json.dumps(
            {
                "matches": [
                    {
                        "signifier": "artificial intelligence",
                        "evidence": "a sentence that was never written",
                    }
                ]
            }
        )
    )
    monkeypatch.setattr(ai26_screen, "_post", post)

    with pytest.raises(ai26_screen.EvidenceMismatch):
        ai26_screen.screen(TEXT, "en", ENTRIES)


def test_retry_success_approves_and_records_attempts(monkeypatch):
    payload = json.dumps(
        {
            "matches": [
                {
                    "signifier": "artificial intelligence",
                    "evidence": "strategy on artificial intelligence",
                }
            ]
        }
    )
    state = {"n": 0}

    def post(_endpoint, _prompt, _body):
        state["n"] += 1
        if state["n"] == 1:
            return "<html>garbage", 13, ""
        return payload, len(payload), "stop"

    monkeypatch.setattr(ai26_screen, "_post", post)
    topics, provenance = ai26_screen.screen(TEXT, "en", ENTRIES)

    assert [t.topic_id for t in topics] == ["artificial intelligence"]
    assert provenance["attempts"] == 2
    assert provenance["finish_reason"] == "stop"


def test_transport_failure_holds_without_leaking_text(monkeypatch):
    def post(*_args):
        raise ai26_screen.TransportFailure("connection refused")

    monkeypatch.setattr(ai26_screen, "_post", post)
    monkeypatch.setattr(
        ai26_screen, "identify", lambda _: LanguageRecord(code="en", confidence=0.99)
    )
    monkeypatch.setattr(ai26_screen, "extract_entities", lambda *a: [])
    monkeypatch.setattr(ai26_screen, "load_signifiers", lambda _: (ENTRIES, "hash"))
    config = Stage0Config(profile="ai26_local", signifier_codebook="ignored.yaml")

    result = ai26_screen.run_ai26({"source_id": "s1", "text": TEXT}, config)

    assert result.status == "error"
    assert result.routing == "hold"
    assert result.reason_codes == ["stage0_error", "transport_error"]
    assert TEXT not in json.dumps(result.model_dump(), ensure_ascii=False)


def test_non_loopback_endpoint_is_refused_before_any_request(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("no request may be attempted with a non-loopback endpoint")

    monkeypatch.setattr(ai26_screen.requests, "post", forbidden)
    monkeypatch.setenv(ai26_screen.ENDPOINT_ENV, "http://192.0.2.10:11434")

    with pytest.raises(ai26_screen.Stage0ConfigError):
        ai26_screen.screen(TEXT, "en", ENTRIES)


def test_endpoint_is_configurable_on_loopback(monkeypatch):
    monkeypatch.setenv(ai26_screen.ENDPOINT_ENV, "http://127.0.0.1:11500")
    post, calls = _reply(json.dumps({"matches": []}))
    monkeypatch.setattr(ai26_screen, "_post", post)

    ai26_screen.screen(TEXT, "en", ENTRIES)

    assert calls == ["http://127.0.0.1:11500/api/chat"]


def test_boilerplate_is_stripped_and_offsets_point_into_the_original():
    html = (
        "<html><head><script>var leak = 'artificial intelligence';</script></head>"
        "<body><p>The government published a strategy on artificial   intelligence today.</p></body></html>"
    )
    screened, mapping = ai26_screen.strip_boilerplate(html)

    assert "<script" not in screened and "var leak" not in screened
    assert "artificial   intelligence" not in screened  # whitespace collapsed

    evidence = "strategy on artificial intelligence"
    start, end = ai26_screen.evidence_offsets(evidence, screened, mapping, html)
    # The span must be tight: it is the evidence itself mapped back through collapsed whitespace, not the page.
    assert " ".join(html[start:end].split()) == evidence
    assert html[start:end].startswith("The government") is False


def test_evidence_that_only_exists_inside_a_script_block_is_rejected(monkeypatch):
    html = "<div><script>artificial intelligence</script>nothing here</div>"
    assert "artificial intelligence" not in ai26_screen.strip_boilerplate(html)[0]


def test_truncation_is_recorded_and_never_silently_rejects(monkeypatch):
    long_text = "artificial intelligence " * 800
    post, _ = _reply(json.dumps({"matches": []}))
    monkeypatch.setattr(ai26_screen, "_post", post)

    _, provenance = ai26_screen.screen(long_text, "en", ENTRIES)

    assert provenance["truncated"] is True
    assert (
        provenance["original_length"]
        > provenance["screened_length"]
        == ai26_screen.MAX_SCREENED_CHARS
    )


def test_unavailable_text_holds_and_fabricates_nothing():
    """Reference case from the issue: the TikTok record must hold, not reject and not invent topics."""
    config = Stage0Config(profile="ai26_local")
    result = ai26_screen.run_ai26(
        {"source_id": "7716895997799992598", "video_description": ""}, config
    )

    assert result.routing == "hold"
    assert result.reason_codes == ["text_unavailable"]
    assert result.topics == []
    assert result.mentions == []


def test_malformed_response_on_the_reference_record_holds(monkeypatch):
    monkeypatch.setattr(
        ai26_screen, "identify", lambda _: LanguageRecord(code="en", confidence=0.99)
    )
    monkeypatch.setattr(ai26_screen, "extract_entities", lambda *a: [])
    monkeypatch.setattr(ai26_screen, "load_signifiers", lambda _: (ENTRIES, "hash"))

    def post(*_args):
        raise ai26_screen.ModelSchemaError("no matches key")

    monkeypatch.setattr(ai26_screen, "_post", post)
    result = ai26_screen.run_ai26(
        {"source_id": "7716895997799992598", "text": TEXT},
        Stage0Config(profile="ai26_local", signifier_codebook="ignored.yaml"),
    )

    assert result.routing == "hold"
    assert result.status == "error"
    assert result.reason_codes == ["stage0_error", "model_schema_invalid"]
    assert result.topics == []


def test_measurements_land_in_features_not_tool_versions(monkeypatch):
    monkeypatch.setattr(
        ai26_screen, "identify", lambda _: LanguageRecord(code="en", confidence=0.99)
    )
    monkeypatch.setattr(ai26_screen, "extract_entities", lambda *a: [])
    monkeypatch.setattr(ai26_screen, "load_signifiers", lambda _: (ENTRIES, "hash"))
    payload = json.dumps(
        {
            "matches": [
                {
                    "signifier": "artificial intelligence",
                    "evidence": "strategy on artificial intelligence",
                }
            ]
        }
    )
    monkeypatch.setattr(ai26_screen, "_post", lambda *a: (payload, len(payload), "stop"))

    result = ai26_screen.run_ai26(
        {"source_id": "s1", "text": TEXT},
        Stage0Config(profile="ai26_local", signifier_codebook="ignored.yaml"),
    )

    assert result.routing == "approved"
    assert result.features["truncated"] is False
    assert result.features["attempts"] == 1
    assert result.features["evidence_spans"][0]["start"] == TEXT.find("strategy on artificial")
    assert all(isinstance(value, str) for value in result.tool_versions.values())
