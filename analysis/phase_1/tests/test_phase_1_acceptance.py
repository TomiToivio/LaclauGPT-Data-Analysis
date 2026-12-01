"""Methodology acceptance for phase 1: what the model is asked, and what it is never asked (#675).

The unit tests next door prove the steps run. These prove the *analysis* stays inside phase 1, because
the expensive failure is not a crash — it is a pipeline that quietly classifies ideology, or that
describes a silent video as if it had heard it.

The synthetic fixtures are the cases the issue names: text-only, still image, video, both media
present, conflicting text and image evidence, an ambiguous group label, and ordinary left/right policy
that must not be turned into a populism finding.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from social_semiotics import (  # noqa: E402
    Phase1Store,
    SourceItem,
    run_phase_1,
    step_2_multimodal_analysis,
    step_3_video_analysis,
    step_4_social_semiotics,
)

TEXT = (
    "Hallitus esittää tekoälyä koskevaa lakia. Opposition mukaan valvonta jää liian ohueksi, "
    "ja kansalaisjärjestöt vaativat riippumatonta viranomaista."
)


class Recorder:
    """A model stand-in that records exactly what it was asked and answers plausibly."""

    def __init__(self, reply: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.reply = reply

    def __call__(self, prompt: str, media: str) -> str:
        self.calls.append((prompt, media))
        if self.reply is not None:
            return self.reply
        if media.endswith((".jpg", ".png", ".jpeg")):
            return "A person stands at a lectern; a party logo is visible behind them."
        if media.endswith((".mp4", ".mov", ".mkv")):
            return "The speaker walks to the lectern and begins speaking; no audible audio was accessible."
        return (
            "The item reports a government bill on artificial intelligence and an opposition objection "
            "that oversight is too thin, alongside a civil-society demand for an independent authority. "
            "Actors: the government, the opposition, civil-society organisations. "
            "Observation: the claims are attributed to named institutional positions. "
            "Interpretation: the contrast between 'government' and 'opposition' organises the item. "
            "Limitations: no audience data and no outcome of the debate are available."
        )

    @property
    def prompts(self) -> list[str]:
        return [prompt for prompt, _ in self.calls]


def step(result, name: str):
    """One step's result, asserted present: a missing step is a failure of the pipeline, not a `None`."""
    found = result.step(name)
    assert found is not None, f"{name} did not run"
    return found


def run(tmp_path: pathlib.Path, item: SourceItem, model: Recorder | None = None):
    model = model or Recorder()
    store = Phase1Store(tmp_path / "phase1.sqlite3")
    result = run_phase_1(item, store, analyze=model)
    return result, model, store


def test_text_only_reaches_the_analysis_without_touching_a_media_model(tmp_path):
    result, model, _ = run(tmp_path, SourceItem(source_id="s1", project_id="ai26", text=TEXT))

    assert result.failed == []
    assert all(not media.endswith((".jpg", ".png", ".mp4")) for _, media in model.calls)
    multimodal = result.step("multimodal_analysis")
    video = result.step("video_analysis")
    assert multimodal is not None and multimodal.status == "skipped"
    assert video is not None and video.status == "skipped"


def test_the_stored_record_says_which_modes_the_analysis_had(tmp_path):
    result, _, _ = run(tmp_path, SourceItem(source_id="s1", project_id="ai26", text=TEXT))

    post = step(result, "postprocess")
    assert post.output["modes_available"] == ["text"]
    assert post.output["modes_unavailable"] == ["transcript", "image", "video"]


def test_an_image_run_records_text_and_image_and_still_skips_video(tmp_path, tmp_path_factory):
    image = tmp_path / "frame.jpg"
    image.write_bytes(b"\xff\xd8\xff")  # the pipeline never decodes it; the model is injected
    result, model, _ = run(
        tmp_path, SourceItem(source_id="s2", project_id="ai26", text=TEXT, image_path=str(image))
    )

    assert step(result, "multimodal_analysis").done
    post = step(result, "postprocess")
    assert post.output["modes_available"] == ["text", "image"]
    assert "video" in post.output["modes_unavailable"]


def test_a_video_run_records_video_and_the_transcript_it_actually_got(tmp_path, tmp_path_factory):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    keyframe = tmp_path / "keyframe.jpg"
    keyframe.write_bytes(b"\xff\xd8\xff")

    store = Phase1Store(tmp_path / "phase1.sqlite3")
    result = run_phase_1(
        SourceItem(source_id="s3", project_id="ai26", text=TEXT, video_path=str(video)),
        store,
        analyze=Recorder(),
        extract_transcript=lambda _path: "Puhe alkaa. Kiitos.",
        extract_keyframe=lambda _path: str(keyframe),
    )

    post = step(result, "postprocess")
    assert post.output["modes_available"] == ["text", "transcript", "image", "video"]


def test_conflicting_text_and_image_evidence_arrive_labelled_and_separate(tmp_path):
    image = tmp_path / "frame.jpg"
    image.write_bytes(b"\xff\xd8\xff")
    result, model, _ = run(
        tmp_path, SourceItem(source_id="s4", project_id="ai26", text=TEXT, image_path=str(image))
    )

    analysis_prompt, analysis_media = model.calls[-1]
    assert "SOURCE TEXT (fi):" in analysis_media
    assert "IMAGE DESCRIPTION:" in analysis_media
    assert analysis_media.index("SOURCE TEXT") < analysis_media.index("IMAGE DESCRIPTION")
    assert result.analysis


def test_the_video_prompt_forbids_inventing_what_it_cannot_hear():
    prompt = step_3_video_analysis.PROMPT

    assert "only if actually accessible" in prompt or "only what is observable" in prompt
    assert "Do not infer political positions" in prompt


def test_the_image_prompt_forbids_inferring_positions_from_a_still():
    prompt = step_2_multimodal_analysis.PROMPT

    assert "Describe only what is visible" in prompt
    assert "Do not infer political positions" in prompt


def test_the_analysis_prompt_describes_politics_without_classifying_it():
    """Phase 1 describes ideological content; labelling a formation is phase 2's job."""
    prompt = step_4_social_semiotics.PROMPT

    assert "political or ideological content" in prompt
    assert "Do not classify ideology" in prompt
    assert "populism" in prompt
    # A prohibition, not a request: the word may appear only after "Do not classify".
    for forbidden_request in ("nodal point", "chain of equivalence", "antagonism", "hegemonic"):
        assert forbidden_request not in prompt.lower()


def test_no_step_asks_the_model_for_a_label_or_a_score(tmp_path):
    result, model, _ = run(tmp_path, SourceItem(source_id="s5", project_id="ai26", text=TEXT))

    assert all("label" not in prompt.lower() for prompt in model.prompts)
    for step in result.steps:
        assert "label" not in step.output and "ideology" not in step.output
        assert "populism" not in step.output


def test_the_record_carries_no_discourse_analysis_fields(tmp_path):
    """The phase boundary is data too: nothing here can hold a phase-2 result."""
    result, _, _ = run(tmp_path, SourceItem(source_id="s6", project_id="ai26", text=TEXT))

    keys = {key for step in result.steps for key in step.output}
    for phase_2_key in ("nodal_points", "equivalence", "antagonism", "hegemony", "frontier"):
        assert phase_2_key not in keys


def test_an_ambiguous_group_reference_is_passed_through_unaltered(tmp_path):
    ambiguous = "Ryhmä katsojien edustajat puhuivat, mutta kuva ei näytä keitä he ovat."
    result, model, _ = run(tmp_path, SourceItem(source_id="s7", project_id="ai26", text=ambiguous))

    assert ambiguous in model.calls[-1][1]
    assert result.analysis


def test_ordinary_policy_content_is_analysed_not_coded(tmp_path):
    """Left/right policy is material for description, not a trigger for a populism verdict."""
    policy = (
        "Vasemmistoliitto vaatii suurempia veroja ja oikeistopuolueet kevyempää sääntelyä. "
        "Keskustelu koskee veropolitiikkaa, ei kansan ja eliitin vastakkainasettelua."
    )
    result, _, _ = run(tmp_path, SourceItem(source_id="s8", project_id="ai26", text=policy))

    assert step(result, "social_semiotics").done
    lowered = result.analysis.lower()
    for verdict in ("this is populism", "populist", "hegemonic formation"):
        assert verdict not in lowered


@pytest.mark.parametrize("missing", ["source_id", "project_id"])
def test_the_boundary_models_refuse_an_item_without_an_identity(missing):
    from pydantic import ValidationError

    payload = {"source_id": "s9", "project_id": "ai26", "text": TEXT}
    payload[missing] = ""

    with pytest.raises(ValidationError):
        SourceItem(**payload)


def test_a_resumed_run_does_not_re_ask_the_model(tmp_path):
    item = SourceItem(source_id="s10", project_id="ai26", text=TEXT)
    _, first_calls, store = run(tmp_path, item)

    second = Recorder()
    run_phase_1(item, store, analyze=second)

    assert first_calls.calls, "the first run should have called the model"
    assert second.calls == [], "a completed run must not call the model again"
