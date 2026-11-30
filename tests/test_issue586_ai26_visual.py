import json
import shutil
import subprocess

import pytest

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.llm.base import LLMCallProvenance, LLMResponse
from laclaugpt_data_analysis.stages.ai26_visual import observe_ai26_media, visual_observations


class Provider:
    invalid = False

    def chat(self, request):
        assert request.images
        assert request.allow_cloud_fallback is False
        from pathlib import Path

        assert all(Path(image).is_file() for image in request.images)
        data = (
            {"visible_change": "The background changes colour."}
            if len(request.images) > 1
            else {"denotation": ["A coloured background."], "visible_text": []}
        )
        return LLMResponse(
            "invalid" if self.invalid else json.dumps(data),
            LLMCallProvenance("local", "mock", "mock", "local", "mock"),
        )


def video_record(path):
    return CanonicalRecord(
        source_url="https://example.invalid/item",
        content={
            "text": "Original caption.",
            "media_references": [{"kind": "video", "ref": "source-video", "local_ref": str(path)}],
        },
    )


def test_disabled_never_calls_decoder_or_provider(monkeypatch, tmp_path):
    path = tmp_path / "clip.mp4"
    path.touch()
    record = video_record(path)

    def unexpected(*args, **kwargs):
        pytest.fail("disabled media called ffmpeg")

    monkeypatch.setattr(subprocess, "run", unexpected)
    observe_ai26_media(record, None, "mock")
    assert record.intermediate.stage_outputs == {
        "ai26_frame": [{"status": "disabled"}],
        "ai26_video": [{"status": "disabled"}],
    }
    assert record.content.text == "Original caption."


@pytest.mark.parametrize("stage", ["frame", "video"])
def test_missing_media_and_recovery(stage, monkeypatch, tmp_path):
    if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
        pytest.skip("optional local video tools unavailable")
    monkeypatch.setenv(f"LACLAUGPT_AI26_{stage.upper()}_ENABLED", "true")
    path = tmp_path / "clip.mp4"
    record = video_record(path)
    provider = Provider()
    observe_ai26_media(record, provider, "mock")
    assert record.intermediate.stage_outputs[f"ai26_{stage}"][0]["status"] == "missing_media"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x64:rate=8:duration=2",
            "-an",
            str(path),
        ],
        check=True,
    )
    observe_ai26_media(record, provider, "mock")
    observations = visual_observations(record)
    assert len(observations) == (4 if stage == "frame" else 1)
    assert all(row["media_ref"] == "source-video" for row in observations)
    assert observations[0]["sample_seconds"] == ([0] if stage == "frame" else [0, 0.5, 1, 1.5])
    provider.invalid = True
    observe_ai26_media(record, provider, "mock")
    assert not visual_observations(record)
    provider.invalid = False
    observe_ai26_media(record, provider, "mock")
    assert visual_observations(record) == observations
