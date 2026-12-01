"""The model-output harness must refuse to run on fixtures that would make its findings false (#675).

A report is only as good as the material it fed the model. The harness once ran its video cases with an
unrelated still as the keyframe, and the resulting visual findings were wrong in a way no regex could
catch — the report looked like evidence. These tests pin the guard that makes that impossible.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "analysis" / "phase_1"))


def load_harness():
    spec = importlib.util.spec_from_file_location(
        "model_outputs", REPO / "analysis" / "phase_1" / "model_outputs.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["model_outputs"] = module
    spec.loader.exec_module(module)
    return module


def test_a_keyframe_from_another_source_is_refused(tmp_path):
    harness = load_harness()

    fault = harness.fixture_fault(
        "video",
        video_path=str(tmp_path / "clip.mp4"),
        keyframe=str(tmp_path / "frames" / "crop.jpg"),
        keyframe_source="/somewhere/else/still.jpg",
        still_fixture=str(tmp_path / "frame.jpg"),
    )

    assert fault is not None
    assert "not from" in fault


def test_the_still_fixture_reused_as_a_video_keyframe_is_refused(tmp_path):
    """This is the failure that actually happened: the still stood in for the keyframe."""
    harness = load_harness()
    still = str(tmp_path / "frame.jpg")

    fault = harness.fixture_fault(
        "silent_video",
        video_path=str(tmp_path / "clip.mp4"),
        keyframe=still,
        keyframe_source=str(tmp_path / "clip.mp4"),
        still_fixture=still,
    )

    assert fault is not None
    assert "still-image fixture" in fault


def test_a_missing_keyframe_is_a_refusal_not_a_green_run(tmp_path):
    harness = load_harness()

    fault = harness.fixture_fault(
        "video",
        video_path=str(tmp_path / "clip.mp4"),
        keyframe="",
        keyframe_source=str(tmp_path / "clip.mp4"),
        still_fixture=str(tmp_path / "frame.jpg"),
    )

    assert fault is not None
    assert "no keyframe" in fault


def test_a_sound_video_case_has_no_fault(tmp_path):
    harness = load_harness()
    clip = str(tmp_path / "clip.mp4")

    assert (
        harness.fixture_fault(
            "video",
            video_path=clip,
            keyframe=str(tmp_path / "frames" / "keyframe.jpg"),
            keyframe_source=clip,
            still_fixture=str(tmp_path / "frame.jpg"),
        )
        is None
    )


def test_non_video_cases_are_out_of_scope(tmp_path):
    harness = load_harness()

    assert (
        harness.fixture_fault(
            "image",
            video_path="",
            keyframe=str(tmp_path / "frame.jpg"),
            keyframe_source="",
            still_fixture=str(tmp_path / "frame.jpg"),
        )
        is None
    )


def test_the_report_records_where_the_keyframe_came_from(tmp_path):
    """A reader must be able to check the claim, not take the harness's word for it."""
    harness = load_harness()

    rendered = harness.render(
        {
            "generated_at": "2026-12-02T00:00:00+00:00",
            "model": "fake",
            "endpoint_host": "localhost",
            "prompt_digest": "deadbeef",
            "cases": [
                {
                    "case": "video",
                    "steps": {"preprocess": "done"},
                    "modes": {"text": True, "video": True},
                    "analysis": "A clip.",
                    "checks": [("analysis produced", True, "")],
                    "failed": [],
                    "fixtures": {"keyframe": "/tmp/k.jpg", "source": "/tmp/clip.mp4"},
                }
            ],
        }
    )

    assert '"source": "/tmp/clip.mp4"' in rendered
    assert "fixtures:" in rendered


def test_a_host_without_ffmpeg_reports_it_instead_of_crashing(tmp_path, monkeypatch):
    """The fixture check exists so a run does not spend model time discovering a missing dependency."""
    harness = load_harness()

    def missing(*_args, **_kwargs):
        raise FileNotFoundError("ffmpeg")

    monkeypatch.setattr(harness, "make_video", missing)

    assert harness.fixture_problem("video", tmp_path) == "ffmpeg is not installed"


def test_a_host_whose_ffmpeg_cannot_make_the_fixture_says_so(tmp_path, monkeypatch):
    import subprocess

    harness = load_harness()

    def broken(*_args, **_kwargs):
        raise subprocess.CalledProcessError(234, ["ffmpeg"])

    monkeypatch.setattr(harness, "make_image", broken)

    problem = harness.fixture_problem("image", tmp_path)
    assert problem is not None and "lavfi" in problem


def test_the_text_case_needs_no_fixture(tmp_path):
    harness = load_harness()

    assert harness.fixture_problem("text", tmp_path) is None
