"""The video call must carry the prompt, in the shape a video model actually reads (#675).

A working localhost invocation of a Qwen-style multimodal endpoint sends the video and the instruction as
two content parts of one user message, media first. The adapter here previously put the instruction in a
`system` message and replaced the user text with the literal string "Describe the media." — against a
model that reads a single user turn, the carefully worded step-3 prompt never arrived.

These tests pin the shape, the size guard and the environment wiring, without a network call.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from analysis.phase_1.social_semiotics.inference import analyze_endpoint, endpoint_analyze_from_env

REPLY = {"choices": [{"message": {"content": "observed"}, "finish_reason": "stop"}]}


def call(tmp_path: Path, *, kind: str, payload: bytes = b"fixture", **kwargs):
    media = tmp_path / ("clip.mp4" if kind == "video" else "frame.jpg")
    media.write_bytes(payload)
    with patch(
        "analysis.phase_1.social_semiotics.inference.urlopen",
        return_value=io.BytesIO(json.dumps(REPLY).encode()),
    ) as send:
        answer = analyze_endpoint(
            "Describe the clip in temporal order.",
            str(media),
            base_url="http://127.0.0.1:8000/v1",
            model="qwen3.8-flash",
            media_kind=kind,
            **kwargs,
        )
    return answer, json.loads(send.call_args.args[0].data)


class TestTheRequest:
    def test_the_prompt_travels_with_the_video(self, tmp_path):
        answer, payload = call(tmp_path, kind="video")

        assert answer == "observed"
        content = payload["messages"][0]["content"]
        assert content[0]["type"] == "video_url"
        assert content[0]["video_url"]["url"].startswith("data:video/mp4;base64,")
        assert content[1] == {"type": "text", "text": "Describe the clip in temporal order."}

    def test_there_is_no_system_message_the_model_would_ignore(self, tmp_path):
        _answer, payload = call(tmp_path, kind="video")

        assert [message["role"] for message in payload["messages"]] == ["user"]

    def test_the_media_precedes_the_instruction(self, tmp_path):
        _answer, payload = call(tmp_path, kind="video")

        assert [part["type"] for part in payload["messages"][0]["content"]] == ["video_url", "text"]

    def test_an_image_uses_the_same_shape(self, tmp_path):
        _answer, payload = call(tmp_path, kind="image")

        content = payload["messages"][0]["content"]
        assert content[0]["type"] == "image_url"
        assert content[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    def test_a_text_only_call_keeps_the_system_prompt_and_the_source_text(self, tmp_path):
        with patch(
            "analysis.phase_1.social_semiotics.inference.urlopen",
            return_value=io.BytesIO(json.dumps(REPLY).encode()),
        ) as send:
            analyze_endpoint(
                "Analyse this text.",
                "the source text",
                base_url="http://x/v1",
                model="m",
                media_kind=None,
            )

        payload = json.loads(send.call_args.args[0].data)
        assert payload["messages"][0] == {"role": "system", "content": "Analyse this text."}
        assert payload["messages"][1]["content"] == [{"type": "text", "text": "the source text"}]

    def test_the_model_and_token_budget_are_sent(self, tmp_path):
        _answer, payload = call(tmp_path, kind="video")

        assert payload["model"] == "qwen3.8-flash"
        assert payload["max_tokens"] == 2048


class TestTheSizeGuard:
    def test_an_oversized_video_is_refused_before_the_request_is_built(self, tmp_path):
        with pytest.raises(ValueError, match="above the .*-byte limit"):
            call(tmp_path, kind="video", payload=b"x" * 2048, max_media_bytes=1024)

    def test_the_limit_is_configurable_for_larger_clips(self, tmp_path):
        answer, _payload = call(tmp_path, kind="video", payload=b"x" * 2048, max_media_bytes=4096)

        assert answer == "observed"


class TestEnvironmentWiring:
    def test_the_localhost_defaults_are_used_when_nothing_is_configured(self, monkeypatch):
        for name in (
            "LACLAUGPT_VIDEO_BASE_URL",
            "LACLAUGPT_LLM_BASE_URL",
            "LACLAUGPT_VIDEO_MODEL",
            "LACLAUGPT_LLM_MODEL",
        ):
            monkeypatch.delenv(name, raising=False)
        analyze = endpoint_analyze_from_env()

        import analysis.phase_1.social_semiotics.inference as inference

        assert inference.DEFAULT_BASE_URL.startswith("http://127.0.0.1")
        assert callable(analyze)

    def test_a_configured_endpoint_and_model_are_used(self, tmp_path, monkeypatch):
        monkeypatch.setenv("LACLAUGPT_VIDEO_BASE_URL", "http://127.0.0.1:9000/v1")
        monkeypatch.setenv("LACLAUGPT_VIDEO_MODEL", "local-video-model")
        media = tmp_path / "clip.mp4"
        media.write_bytes(b"fixture")
        analyze = endpoint_analyze_from_env()

        with patch(
            "analysis.phase_1.social_semiotics.inference.urlopen",
            return_value=io.BytesIO(json.dumps(REPLY).encode()),
        ) as send:
            assert analyze("prompt", str(media)) == "observed"

        request = send.call_args.args[0]
        payload = json.loads(request.data)
        assert request.full_url == "http://127.0.0.1:9000/v1/chat/completions"
        assert payload["model"] == "local-video-model"

    def test_a_text_block_is_not_mistaken_for_a_path(self, monkeypatch):
        """Text-only AI26 must reach the text path even when the text is long."""
        analyze = endpoint_analyze_from_env()
        text = "the source text " * 400  # 6 KB, no media suffix

        with patch(
            "analysis.phase_1.social_semiotics.inference.urlopen",
            return_value=io.BytesIO(json.dumps(REPLY).encode()),
        ) as send:
            assert analyze("prompt", text) == "observed"

        payload = json.loads(send.call_args.args[0].data)
        assert "video_url" not in json.dumps(payload)
        assert payload["messages"][1]["content"][0]["text"].startswith("the source text")


class TestTokenBudget:
    def test_the_budget_is_sent_and_configurable(self, tmp_path):
        _answer, payload = call(tmp_path, kind="video", max_tokens=6000)

        assert payload["max_tokens"] == 6000

    def test_a_truncated_reply_names_the_budget(self, tmp_path):
        """A cut-off analysis is a configuration problem, and the error has to say so."""
        media = tmp_path / "clip.mp4"
        media.write_bytes(b"fixture")
        truncated = {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]}
        with patch(
            "analysis.phase_1.social_semiotics.inference.urlopen",
            return_value=io.BytesIO(json.dumps(truncated).encode()),
        ):
            with pytest.raises(ValueError, match="cut off at the 2048-token limit"):
                analyze_endpoint(
                    "prompt",
                    str(media),
                    base_url="http://127.0.0.1:8000/v1",
                    model="m",
                    media_kind="video",
                )
