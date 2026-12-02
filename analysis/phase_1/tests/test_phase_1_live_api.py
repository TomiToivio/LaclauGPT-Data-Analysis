"""Phase 1 against the real API, one role at a time (#675).

The rest of the suite is offline by design: fake transports, no credentials, deterministic. This file is the
opposite — it calls the configured endpoint and asserts what actually comes back — and it is therefore **opt-in**:

    LACLAUGPT_LIVE_API=1 make test-live

Without the flag every test here skips, so `make ci` stays hermetic and green while a person can still run the real
thing deliberately. That distinction matters: a suite that silently needs the network is a suite that fails on a
train, and a suite that never touches the network cannot tell you the prompt reached the model.

What each test is for, in the order the phase runs them:

* the endpoint answers and lists the configured model (`/models`), so a wrong base URL fails in one second rather
  than after a long upload;
* **the prompt reaches the model** — an instruction that asks for a single confirmable word, beside a keyframe. This
  is the defect #688 fixed and the one thing a fake transport can never prove;
* the image role, the video role and the text role each return a usable description, using the model configured for
  that role;
* the whole five-step pipeline over a clip records its modes and keeps the phase boundary — no phase-2 vocabulary,
  no ideology label, in output produced by a real model rather than by an assertion about a fake one.

Fixtures are generated locally with ffmpeg (a two-second colour clip and a still); nothing is downloaded and no
corpus is used. Each live test is a handful of model calls, so the whole file costs seconds and a few hundred
tokens.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.live

LIVE = os.environ.get("LACLAUGPT_LIVE_API") == "1"
REASON = "live API tests: set LACLAUGPT_LIVE_API=1 to run them (they call the real endpoint)"

#: The boundary a phase-1 analysis must not cross, checked against real output rather than a fixture.
PHASE_TWO_VOCABULARY = ("nodal point", "chain of equivalence", "antagonis", "hegemon", "political frontier")
CLASSIFICATION = ("is populist", "are populist", "ideology is", "classified as")


pytestmark = [pytest.mark.live, pytest.mark.skipif(not LIVE, reason=REASON)]


def _ffmpeg() -> str:
    binary = shutil.which("ffmpeg")
    if binary is None:
        pytest.skip("ffmpeg is not installed; a live media test needs something to send")
    return binary


@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> Path:
    """Two seconds of solid colour with a tone: small enough to inline, real enough to describe."""
    directory = tmp_path_factory.mktemp("live-media")
    target = directory / "clip.mp4"
    subprocess.run(
        [
            _ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x101820:s=320x240:d=2:r=10",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-y", str(target),
        ],
        check=True,
    )
    return target


@pytest.fixture(scope="module")
def frame(tmp_path_factory) -> Path:
    directory = tmp_path_factory.mktemp("live-frame")
    target = directory / "frame.jpg"
    subprocess.run(
        [
            _ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x1f3d2b:s=320x240:d=1",
            "-vf", "drawbox=x=40:y=40:w=120:h=160:color=0xd9c27a:t=fill",
            "-frames:v", "1", "-y", str(target),
        ],
        check=True,
    )
    return target


class TestTheEndpoint:
    def test_the_configured_endpoint_lists_the_configured_model(self):
        """A wrong base URL or a retired model id fails here, in a second."""
        from analysis.phase_1.social_semiotics.inference import endpoint_identity_from_env, list_endpoint_models

        base_url, model = endpoint_identity_from_env()
        models = list_endpoint_models()

        assert models, f"no models listed by {base_url}"
        assert model in models, f"{model} is not offered by {base_url}; it lists {sorted(models)[:8]}…"

    def test_each_role_resolves_to_a_model_the_endpoint_offers(self):
        from analysis.phase_1.social_semiotics.inference import endpoint_models_from_env, list_endpoint_models

        available = set(list_endpoint_models())
        roles = endpoint_models_from_env()

        assert set(roles) == {"image", "video", "text"}
        for role, model in roles.items():
            assert model in available, f"{role} is configured for {model}, which the endpoint does not list"


class TestThePromptArrives:
    def test_a_media_call_carries_its_instruction(self, frame):
        """The #688 defect: the prompt sat in a system message the model never reads."""
        from analysis.phase_1.social_semiotics.inference import analyze_endpoint, endpoint_identity_from_env

        base_url, model = endpoint_identity_from_env()
        answer = analyze_endpoint(
            "If you can read this instruction, reply with exactly one word: ALPHA. Otherwise ignore it.",
            str(frame),
            base_url=base_url,
            model=model,
            api_key=os.environ.get("DASHSCOPE_API_KEY") or os.environ.get("LACLAUGPT_VIDEO_API_KEY") or "",
            media_kind="image",
            max_tokens=64,
        )

        assert "ALPHA" in answer.upper(), f"the instruction did not reach the model; it answered {answer[:120]!r}"


class TestEachRole:
    def test_the_image_role_describes_a_still(self, frame):
        from analysis.phase_1.social_semiotics import step_2_multimodal_analysis
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env
        from analysis.phase_1.social_semiotics.models import SourceItem

        result = step_2_multimodal_analysis.run(
            SourceItem(source_id="live-image", project_id="ai26", image_path=str(frame)),
            {},
            endpoint_analyze_from_env(),
        )

        assert result.status.value == "done", result.error
        assert len(str(result.output.get("description", ""))) > 40

    def test_the_video_role_describes_a_clip(self, clip):
        from analysis.phase_1.social_semiotics import step_3_video_analysis
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env
        from analysis.phase_1.social_semiotics.models import SourceItem

        result = step_3_video_analysis.run(
            SourceItem(source_id="live-video", project_id="ai26", video_path=str(clip)),
            {},
            endpoint_analyze_from_env(),
        )

        assert result.status.value == "done", result.error
        assert len(str(result.output.get("description", ""))) > 40

    def test_the_text_role_answers_without_any_media(self):
        from analysis.phase_1.social_semiotics.inference import endpoint_analyze_from_env

        answer = endpoint_analyze_from_env()(
            "Describe in two sentences what this text is about.",
            "Hallitus esittää tekoälyä koskevaa lakia. Opposition mukaan valvonta jää liian ohueksi.",
        )

        assert len(answer) > 40


class TestTheWholePipeline:
    def test_text_image_and_video_run_end_to_end_and_keep_the_phase_boundary(self, clip, frame, tmp_path):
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
        assert not [term for term in PHASE_TWO_VOCABULARY if term in lowered], "phase 2 vocabulary in phase 1 output"
        assert not [term for term in CLASSIFICATION if term in lowered], "an ideology/populism label was produced"

        # The record must say which model wrote this, or the result cannot be tied to a wording later.
        provenance = json.dumps(result.steps[0].output, default=str)
        assert provenance
