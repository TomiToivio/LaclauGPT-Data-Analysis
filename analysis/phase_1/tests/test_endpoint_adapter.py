import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1
from analysis.phase_1.social_semiotics.inference import analyze_endpoint


@pytest.mark.parametrize("kind", [None, "image", "video"])
def test_endpoint_payload(tmp_path: Path, kind):
    media = tmp_path / ("clip.mp4" if kind == "video" else "image.jpg")
    media.write_bytes(b"fixture")
    reply = {"choices": [{"message": {"content": "observed"}, "finish_reason": "stop"}]}
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=io.BytesIO(json.dumps(reply).encode()),
    ) as send:
        assert (
            analyze_endpoint(
                "prompt",
                str(media) if kind else "source text",
                base_url="https://example.invalid/v1",
                model="test",
                media_kind=kind,
            )
            == "observed"
        )
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        assert request.full_url == "https://example.invalid/v1/chat/completions"
        if kind:
            # Media and instruction share one user message, media first: a video endpoint that reads a
            # single user turn must still receive the prompt. The old shape put the prompt in `system`
            # and sent the literal text "Describe the media." beside the file.
            content = payload["messages"][0]["content"]
            assert [part["type"] for part in content] == [f"{kind}_url", "text"]
            assert content[1]["text"] == "prompt"
        else:
            assert payload["messages"][0] == {"role": "system", "content": "prompt"}
            # Text-only content must be a plain string. A content-parts array here is the OpenAI
            # multimodal shape, and an otherwise OpenAI-compatible local server rejects it outright
            # ("cannot unmarshal array into ... messages.content of type string"), which made every
            # text-only step fail against the deployment's own endpoint while this test stayed green
            # because it asserted the array (#675). Media calls still need the parts array below.
            assert payload["messages"][1] == {"role": "user", "content": "source text"}


def test_qwen_text_calls_disable_hidden_thinking_by_default(monkeypatch):
    """Qwen3's reasoning budget used to truncate the written answer at finish_reason=length."""
    monkeypatch.delenv("LACLAUGPT_QWEN_ENABLE_THINKING", raising=False)
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=_reply("fine", "stop"),
    ) as send:
        analyze_endpoint(
            "prompt", "text", base_url="https://example.invalid/v1", model="qwen3.8-flash"
        )
    assert json.loads(send.call_args.args[0].data)["enable_thinking"] is False


def test_qwen_thinking_can_be_enabled_deliberately(monkeypatch):
    monkeypatch.setenv("LACLAUGPT_QWEN_ENABLE_THINKING", "1")
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=_reply("fine", "stop"),
    ) as send:
        analyze_endpoint(
            "prompt", "text", base_url="https://example.invalid/v1", model="qwen3.8-flash"
        )
    assert json.loads(send.call_args.args[0].data)["enable_thinking"] is True


def _reply(content: str, finish_reason: str) -> io.BytesIO:
    return io.BytesIO(
        json.dumps(
            {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]}
        ).encode()
    )


def test_a_truncated_answer_names_the_budget_instead_of_crying_provider_failure():
    """A model that ran out of tokens wrote an analysis; saying "empty response" hides that (#675)."""
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=_reply("a partial analysis", "length"),
    ):
        with pytest.raises(ValueError) as raised:
            analyze_endpoint("prompt", "text", base_url="https://example.invalid/v1", model="m")

    message = str(raised.value)
    assert "truncated" in message
    assert "max_tokens" in message
    assert "LACLAUGPT_PHASE1_MAX_TOKENS" in message


def test_an_empty_answer_is_still_a_different_failure():
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=_reply("", "stop"),
    ):
        with pytest.raises(ValueError, match="Empty model response"):
            analyze_endpoint("prompt", "text", base_url="https://example.invalid/v1", model="m")


def test_the_budget_can_be_raised_per_call():
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=_reply("fine", "stop"),
    ) as send:
        analyze_endpoint(
            "prompt", "text", base_url="https://example.invalid/v1", model="m", max_tokens=9000
        )
    assert json.loads(send.call_args.args[0].data)["max_tokens"] == 9000


def test_image_without_caption(tmp_path: Path):
    item = SourceItem(source_id="1", project_id="ai26", image_path="image.jpg")
    result = run_phase_1(
        item,
        Phase1Store(tmp_path / "test.sqlite"),
        analyze=lambda prompt, media: "Visible representation of a synthetic event. " * 5,
    )
    assert result.analysis
    assert not result.failed
