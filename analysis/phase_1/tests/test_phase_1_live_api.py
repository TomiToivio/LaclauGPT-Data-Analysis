"""Phase 1 against the real API, one role at a time (#675).

The rest of the suite is offline by design: fake transports, no credentials, deterministic. This file is the
opposite — it calls the configured endpoint and asserts what comes back — and it is therefore **opt-in**:

    LACLAUGPT_LIVE_API=1 make test-live

Without the flag every test here skips, so `make ci` stays hermetic while a person can still run the real thing
deliberately. That distinction matters: a suite that silently needs the network fails on a train, and a suite that
never touches the network cannot tell you the prompt reached the model.

The order is the order of discovery, not of the pipeline:

* **the prompt arrives** — an instruction asking for one confirmable word, beside a keyframe. This is the defect
  #688 fixed, and it is the one thing a fake transport can never prove;
* **each role answers** — image, video, text, each through the model configured for that role, each on generated
  media;
* **the pipeline keeps its boundary** — the whole five-step run, real model output, no phase-2 vocabulary and no
  ideology label, with the modes it actually had recorded.

Fixtures are generated locally with ffmpeg (a two-second clip and a still); nothing is downloaded, no corpus is
used, and the file costs a few hundred tokens.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

LIVE = os.environ.get("LACLAUGPT_LIVE_API") == "1"
REASON = "live API tests: set LACLAUGPT_LIVE_API=1 to run them (they call the real endpoint)"

#: What a phase-1 description must not say. Checked against real output rather than a fixture, because the point
#: is the model's restraint, not the harness's.
PHASE_TWO_VOCABULARY = (
    "nodal point",
    "chain of equivalence",
    "antagonis",
    "hegemon",
    "political frontier",
)
CLASSIFICATION = ("is populist", "are populist", "ideology is", "classified as")

pytestmark = [pytest.mark.live, pytest.mark.skipif(not LIVE, reason=REASON)]


def _ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if binary is None:
        pytest.skip("ffmpeg is not installed; a live media test needs something to send")
    return binary


@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> Path:
    """Two seconds of colour with a tone: small enough to inline, real enough to describe."""
    target = tmp_path_factory.mktemp("live-media") / "clip.mp4"
    subprocess.run(
        [
            _ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x101820:s=320x240:d=2:r=10",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-y", str(target),
        ],
        check=True,
    )  # fmt: skip
    return target


@pytest.fixture(scope="module")
def frame(tmp_path_factory) -> Path:
    """A still with one unambiguous feature: a tan rectangle on a dark green field."""
    target = tmp_path_factory.mktemp("live-frame") / "frame.jpg"
    subprocess.run(
        [
            _ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x1f3d2b:s=320x240:d=1",
            "-vf", "drawbox=x=40:y=40:w=120:h=160:color=0xd9c27a:t=fill",
            "-frames:v", "1", "-y", str(target),
        ],
        check=True,
    )  # fmt: skip
    return target


@pytest.fixture(scope="module")
def models() -> dict[str, str]:
    from analysis.phase_1.social_semiotics.inference import endpoint_models_from_env

    return endpoint_models_from_env()


class TestThePromptArrives:
    def test_a_media_call_carries_its_instruction(self, frame):
        """#688: the instruction sat in a system message the model never read, and every call still "worked"."""
        from analysis.phase_1.social_semiotics.inference import (
            analyze_endpoint,
            endpoint_identity_from_env,
        )

        base_url, model = endpoint_identity_from_env()
        answer = analyze_endpoint(
            "If this instruction reached you, reply with exactly one word: ALPHA. Otherwise ignore it.",
            str(frame),
            base_url=base_url,
            model=model,
            api_key=os.environ.get("DASHSCOPE_API_KEY")
            or os.environ.get("LACLAUGPT_VIDEO_API_KEY")
            or os.environ.get("LACLAUGPT_LLM_API_KEY")
            or "",
            media_kind="image",
            max_tokens=64,
        )

        assert "ALPHA" in answer.upper(), (
            f"the instruction did not reach the model; it answered {answer[:120]!r}"
        )

    def test_a_text_call_carries_its_instruction(self):
        from analysis.phase_1.social_semiotics.inference import (
            analyze_endpoint,
            endpoint_identity_from_env,
        )

        base_url, model = endpoint_identity_from_env()
        answer = analyze_endpoint(
            "Reply with exactly one word: BETA.",
            "Tämä on aineistoteksti.",
            base_url=base_url,
            model=model,
            api_key=os.environ.get("DASHSCOPE_API_KEY")
            or os.environ.get("LACLAUGPT_VIDEO_API_KEY")
            or os.environ.get("LACLAUGPT_LLM_API_KEY")
            or "",
            max_tokens=64,
        )

        assert "BETA" in answer.upper(), f"text-only instruction lost; answered {answer[:120]!r}"


class TestEachRole:
    def test_the_image_role_describes_a_still(self, frame, models):
        from analysis.phase_1.social_semiotics import step_2_multimodal_analysis
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env
        from analysis.phase_1.social_semiotics.models import SourceItem

        # The step reads the keyframe the preprocess step produced, not the item's own image path.
        result = step_2_multimodal_analysis.run(
            SourceItem(source_id="live-image", project_id="ai26", image_path=str(frame)),
            {"keyframe_path": str(frame)},
            analyze=endpoint_analyze_from_env(),
        )

        assert result.done, result.error
        assert len(str(result.output.get("description", ""))) > 40
        assert models["image"], "the image role has no model configured"

    def test_the_video_role_describes_a_clip(self, clip, frame, models):
        from analysis.phase_1.social_semiotics import step_3_video_analysis
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env
        from analysis.phase_1.social_semiotics.models import SourceItem

        previous = {
            "multimodal_analysis": {"description": "a keyframe: a tan rectangle on dark green"}
        }
        result = step_3_video_analysis.run(
            SourceItem(source_id="live-video", project_id="ai26", video_path=str(clip)),
            previous,
            analyze=endpoint_analyze_from_env(),
        )

        assert result.done, result.error
        assert len(str(result.output.get("description", ""))) > 40
        assert models["video"], "the video role has no model configured"

    def test_the_text_role_answers_without_any_media(self, models):
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env

        answer = endpoint_analyze_from_env()(
            "Describe in two sentences what this text is about.",
            "Hallitus esittää tekoälyä koskevaa lakia. Opposition mukaan valvonta jää liian ohueksi.",
        )

        assert len(answer) > 40
        assert models["text"]


class TestTheWholePipeline:
    def test_text_image_and_video_run_end_to_end_and_keep_the_phase_boundary(
        self, clip, frame, tmp_path
    ):
        from analysis.phase_1.social_semiotics import Phase1Store, SourceItem, run_phase_1
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env

        item = SourceItem(
            source_id="live-pipeline",
            project_id="ai26",
            text="Ministeri perustelee esitystä kilpailukyvyllä; kriitikot puhuvat perusoikeuksista.",
            language="fi",
            image_path=str(frame),
            video_path=str(clip),
        )
        result = run_phase_1(
            item,
            Phase1Store(tmp_path / "live.sqlite"),
            analyze=endpoint_analyze_from_env(),
            extract_transcript=lambda path: "",
            extract_keyframe=lambda path: str(frame),
        )

        assert not result.failed, [step.error for step in result.failed]
        assert result.modes["text"] and result.modes["image"] and result.modes["video"]

        analysis = result.analysis
        assert len(analysis) > 400, "an analysis this short is not a description of the item"
        lowered = analysis.lower()
        assert not [term for term in PHASE_TWO_VOCABULARY if term in lowered], (
            "phase 2 vocabulary in phase 1 output"
        )
        assert not [term for term in CLASSIFICATION if term in lowered], (
            "an ideology/populism label was produced"
        )

        # The description and the analysis are separate artefacts: the first is evidence, the second is the reading.
        description = result.step("multimodal_analysis")
        assert description is not None and description.done
        assert len(str(description.output.get("description", ""))) > 40
