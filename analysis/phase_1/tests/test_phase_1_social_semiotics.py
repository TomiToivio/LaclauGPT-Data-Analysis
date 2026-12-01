"""Phase 1 must be honest about what it did (#675).

The failure modes this package can have are quiet ones: a skipped step recorded as if it had run, a resume
that repeats a cluster job, a failed analysis leaving the pipeline looking finished, an empty model reply
turned into a result. Each of those produces data that looks complete.

These tests pin the five steps, the skip rules, resume, failure handling and the two model boundaries —
using a fake model, so nothing here needs an endpoint, a GPU or a credential.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

#: .../analysis/phase_1 — the directory that holds the `social_semiotics` package.
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT))

from social_semiotics import Phase1Store, SourceItem, StepStatus, run_phase_1  # noqa: E402
from social_semiotics.models import STEPS, StepResult  # noqa: E402

LONG_ANALYSIS = (
    "The item reports a parliamentary debate about artificial intelligence and employment.\n\n"
    "Actors: two ministers and a union representative, shown in a photograph at a lectern.\n\n"
    "Claims: the proposal is necessary because automation changes the labour market."
)


class FakeModel:
    """A model that answers by prompt, and counts how often each answer was asked for."""

    def __init__(self, *, analysis: str = LONG_ANALYSIS, fail_on: str = "") -> None:
        self.analysis = analysis
        self.fail_on = fail_on
        self.calls: list[str] = []

    def __call__(self, prompt: str, media: str) -> str:
        kind = (
            "image"
            if "Describe this image" in prompt
            else "video"
            if "Describe this video" in prompt
            else "analysis"
        )
        self.calls.append(kind)
        if kind == self.fail_on:
            raise RuntimeError("model endpoint unreachable")
        if kind == "image":
            return "A photograph of two ministers at a lectern in a wood-panelled hall."
        if kind == "video":
            return "A video of a speech: a minister speaks for forty seconds, then applause."
        return self.analysis


def text_item(**overrides) -> SourceItem:
    values = {
        "source_id": "https://example.org/a/1",
        "project_id": "ai26",
        "title": "Ministeri puhui tekoälystä",
        "text": "Tekoäly muuttaa työmarkkinoita, ministeri sanoi.",
        "language": "fi",
    }
    values.update(overrides)
    return SourceItem(**values)


def run(item: SourceItem, store: Phase1Store, *, model=None, **kwargs):
    return run_phase_1(item, store, analyze=model or FakeModel(), **kwargs)


# ---------------------------------------------------------------------------------------- the happy path


def test_a_text_only_source_runs_the_text_steps_and_skips_the_media_steps(tmp_path: Path) -> None:
    result = run(text_item(), Phase1Store(tmp_path / "p1.sqlite3"))

    assert [step.step for step in result.steps] == list(STEPS)
    assert result.step("preprocess").status is StepStatus.DONE
    assert result.step("multimodal_analysis").status is StepStatus.SKIPPED
    assert result.step("multimodal_analysis").reason == "no_image"
    assert result.step("video_analysis").status is StepStatus.SKIPPED
    assert result.step("video_analysis").reason == "no_video"
    assert result.step("social_semiotics").status is StepStatus.DONE
    assert result.step("postprocess").status is StepStatus.DONE


def test_the_source_text_is_carried_forward_unchanged(tmp_path: Path) -> None:
    item = text_item(text="Täsmälleen nämä sanat.")
    result = run(item, Phase1Store(tmp_path / "p1.sqlite3"))

    assert "Täsmälleen nämä sanat." in result.step("preprocess").output["text"]


def test_an_image_source_describes_the_image_and_still_skips_video(tmp_path: Path) -> None:
    result = run(text_item(image_path="/tmp/frame.jpg"), Phase1Store(tmp_path / "p1.sqlite3"))

    assert result.step("multimodal_analysis").status is StepStatus.DONE
    assert "ministers" in result.step("multimodal_analysis").output["description"]
    assert result.step("video_analysis").status is StepStatus.SKIPPED


def test_a_video_source_describes_the_video_and_a_keyframe_serves_the_image_step(
    tmp_path: Path,
) -> None:
    model = FakeModel()
    result = run_phase_1(
        text_item(video_path="/tmp/clip.mp4"),
        Phase1Store(tmp_path / "p1.sqlite3"),
        analyze=model,
        extract_keyframe=lambda path: "/tmp/keyframe.jpg",
        extract_transcript=lambda path: "Transcript of the speech.",
    )

    assert result.step("preprocess").output["has_keyframe"] is True
    assert result.step("preprocess").output["transcript"] == "Transcript of the speech."
    assert result.step("multimodal_analysis").status is StepStatus.DONE
    assert result.step("video_analysis").status is StepStatus.DONE
    assert model.calls == ["image", "video", "analysis"]


def test_the_analysis_is_the_human_readable_output(tmp_path: Path) -> None:
    result = run(text_item(), Phase1Store(tmp_path / "p1.sqlite3"))

    assert result.analysis == LONG_ANALYSIS
    assert result.step("postprocess").output["sections"]["Actors"].startswith("two ministers")


def test_markdown_headings_become_sections_too():
    """A real model writes `### Genre and Format`, not `Genre and Format: …` (#675).

    The colon-only pattern matched nothing on a real document: a 5 130-character analysis with three
    headings produced `sections: {}`, so the structured record claimed the analysis had no structure.
    """
    from analysis.phase_1.social_semiotics.step_5_postprocess import run as postprocess

    analysis = (
        "A lead paragraph describing the item.\n\n"
        "### Genre and Format\nThe item is a digital blog post.\n\n"
        "### Actors and Positioning\nCompanies and states appear as actors.\n\n"
        "### Claims: Two ministers address the public."
    )

    result = postprocess(
        SourceItem(source_id="https://example.invalid/a", project_id="ai26", text="x"),
        {"analysis": analysis, "modes": {"text": True}},
    )

    sections = result.output["sections"]
    assert set(sections) == {"Genre and Format", "Actors and Positioning", "Claims"}
    assert sections["Genre and Format"].startswith("The item is a digital blog post")
    assert sections["Claims"] == "Two ministers address the public."
    assert result.output["summary"].startswith("A lead paragraph")


# --------------------------------------------------------------------------------------------- resume


def test_a_second_run_repeats_no_model_calls(tmp_path: Path) -> None:
    store = Phase1Store(tmp_path / "p1.sqlite3")
    model = FakeModel()
    run(text_item(image_path="/tmp/frame.jpg"), store, model=model)
    calls_after_first = list(model.calls)

    run(text_item(image_path="/tmp/frame.jpg"), store, model=model)

    assert model.calls == calls_after_first, "a completed step must not be run again"


def test_a_failed_step_is_retried_and_the_rest_is_not(tmp_path: Path) -> None:
    store = Phase1Store(tmp_path / "p1.sqlite3")
    broken = FakeModel(fail_on="analysis")
    first = run(text_item(), store, model=broken)
    assert first.step("social_semiotics").status is StepStatus.FAILED
    assert first.step("postprocess") is None, "the run must stop at the failure"

    working = FakeModel()
    second = run(text_item(), store, model=working)

    assert second.step("social_semiotics").status is StepStatus.DONE
    assert working.calls == ["analysis"], "only the failed step should run again"


# -------------------------------------------------------------------------------------------- failures


def test_a_raising_model_is_recorded_with_its_reason(tmp_path: Path) -> None:
    result = run_phase_1(
        text_item(), Phase1Store(tmp_path / "p1.sqlite3"), analyze=FakeModel(fail_on="analysis")
    )

    failed = result.step("social_semiotics")
    assert failed.status is StepStatus.FAILED
    assert "RuntimeError" in failed.error and "unreachable" in failed.error


def test_an_empty_model_reply_is_a_failure_not_a_result(tmp_path: Path) -> None:
    result = run_phase_1(
        text_item(), Phase1Store(tmp_path / "p1.sqlite3"), analyze=FakeModel(analysis="")
    )

    assert result.step("social_semiotics").status is StepStatus.FAILED
    assert "empty analysis" in result.step("social_semiotics").error


def test_a_thin_analysis_is_refused_by_postprocess(tmp_path: Path) -> None:
    result = run_phase_1(
        text_item(), Phase1Store(tmp_path / "p1.sqlite3"), analyze=FakeModel(analysis="Short.")
    )

    step = result.step("postprocess")
    assert step.status is StepStatus.FAILED
    assert "at least 120" in step.error


def test_a_source_without_text_skips_everything_it_cannot_do(tmp_path: Path) -> None:
    result = run(text_item(title="", text=""), Phase1Store(tmp_path / "p1.sqlite3"))

    assert result.step("preprocess").status is StepStatus.SKIPPED
    assert result.step("preprocess").reason == "no_text"
    assert result.step("social_semiotics").status is StepStatus.SKIPPED
    assert result.analysis == ""


# ----------------------------------------------------------------------------------------- persistence


def test_two_projects_may_share_a_source_id_without_colliding(tmp_path: Path) -> None:
    store = Phase1Store(tmp_path / "p1.sqlite3")
    ai26 = text_item(project_id="ai26")
    ep24 = text_item(project_id="ep24")

    run(ai26, store)
    ep24_result = store.results(ep24)

    assert ep24_result.steps == [], "another project's results must not appear"


def test_the_store_round_trips_statuses_and_outputs(tmp_path: Path) -> None:
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item()
    run(item, store)

    reloaded = Phase1Store(tmp_path / "p1.sqlite3").results(item)

    assert [step.step for step in reloaded.steps] == list(STEPS)
    assert reloaded.step("multimodal_analysis").status is StepStatus.SKIPPED
    assert reloaded.analysis == LONG_ANALYSIS


# --------------------------------------------------------------------------------------------- models


def test_an_unknown_step_name_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown step"):
        StepResult(step="summarise", status=StepStatus.DONE)


def test_a_source_item_requires_an_id_and_a_project() -> None:
    with pytest.raises(ValueError):
        SourceItem(source_id="", project_id="ai26")


@pytest.mark.parametrize(
    ("paths", "expected_calls"),
    [
        ({"image_path": "/tmp/image.jpg"}, ["image", "analysis"]),
        ({"video_path": "/tmp/video.mp4"}, ["video", "analysis"]),
    ],
)
def test_media_only_sources_reach_integrated_analysis(tmp_path, paths, expected_calls):
    item = text_item(title="", text="", **paths)
    store = Phase1Store(tmp_path / "p1.sqlite3")
    model = FakeModel()
    result = run(item, store, model=model)

    assert result.step("preprocess").status is StepStatus.DONE
    assert result.step("social_semiotics").status is StepStatus.DONE
    assert result.step("postprocess").status is StepStatus.DONE
    assert model.calls == expected_calls
    assert store.results(item).analysis == LONG_ANALYSIS
    run(item, store, model=model)
    assert model.calls == expected_calls


def test_captionless_video_uses_transcript_and_keyframe(tmp_path):
    result = run(
        text_item(title="", text="", video_path="/tmp/clip.mp4"),
        Phase1Store(tmp_path / "p1.sqlite3"),
        extract_transcript=lambda path: "A transcript.",
        extract_keyframe=lambda path: "/tmp/frame.jpg",
    )
    assert result.step("preprocess").output["transcript"] == "A transcript."
    assert result.step("multimodal_analysis").done
    assert result.step("social_semiotics").done


def test_changed_image_checkpoint_invalidates_only_dependent_results(tmp_path):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item(video_path="/tmp/clip.mp4")
    run(item, store)
    assert store.results(item).step("multimodal_analysis").status is StepStatus.SKIPPED
    # A recovered image result replaces a previously skipped checkpoint.
    store.save(
        item,
        StepResult(
            step="multimodal_analysis",
            status=StepStatus.DONE,
            output={"description": "A recovered frame."},
        ),
        updated_at="later",
    )
    checkpoint = store.results(item)
    assert checkpoint.step("video_analysis").done
    assert checkpoint.step("social_semiotics") is None
    assert checkpoint.step("postprocess") is None

    model = FakeModel()
    result = run(item, store, model=model)
    assert model.calls == ["analysis"]
    assert result.step("postprocess").output["modes_available"] == ["text", "image", "video"]


def test_unchanged_skip_does_not_invalidate_completed_analysis(tmp_path):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item()
    run(item, store)
    model = FakeModel()
    result = run(item, store, model=model)
    assert model.calls == []
    assert result.step("postprocess").done


def test_partial_run_order_is_validated_before_writes(tmp_path):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item()
    with pytest.raises(ValueError, match="pipeline order"):
        run(item, store, steps=("postprocess", "preprocess"))
    assert not store.results(item).steps


@pytest.mark.parametrize("step", STEPS[1:])
def test_partial_run_requires_upstream_checkpoints(tmp_path, step):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item(image_path="/tmp/frame.jpg")
    model = FakeModel()
    with pytest.raises(ValueError, match="requires a completed or skipped"):
        run(item, store, model=model, steps=(step,))
    assert store.results(item).steps == []
    assert model.calls == []


def test_partial_analysis_cannot_bypass_a_failed_media_step(tmp_path):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item(image_path="/tmp/frame.jpg")
    run(item, store, model=FakeModel(fail_on="image"))
    model = FakeModel()
    with pytest.raises(ValueError, match="multimodal_analysis"):
        run(item, store, model=model, steps=("social_semiotics",))
    assert store.results(item).step("social_semiotics") is None
    assert model.calls == []


def test_partial_runs_resume_with_recorded_media_skips(tmp_path):
    store = Phase1Store(tmp_path / "p1.sqlite3")
    item = text_item()
    model = FakeModel()
    run(item, store, model=model, steps=("preprocess", "video_analysis"))
    run(item, store, model=model, steps=("multimodal_analysis",))
    result = run(item, store, model=model, steps=("social_semiotics", "postprocess"))
    assert result.step("postprocess").done
    assert model.calls == ["analysis"]
