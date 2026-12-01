"""Three profiles, one pipeline: resolution order, model maps and refusal (#642).

The tests that matter most here are the two that protect production:

* the Laskin deployment value ``linux-server-distributed`` must resolve to the laskin profile, not
  raise — that variable is set in the live environment and a name collision would have taken the
  pipeline down;
* a video step must be refused on laskin and localhost, because Roihu is the only environment with
  a video-capable model, and silently attempting it elsewhere wastes a job and produces nothing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from laclaugpt_data_analysis.runtime_profile import (
    LASKIN,
    LOCALHOST,
    LOCALHOST_LOCAL_MODEL,
    ROIHU,
    ProfileError,
    UnsupportedModalityError,
    describe,
    get_profile,
    missing_requirements,
    persist_profile,
    profile_file,
    read_persisted_profile,
    resolve_profile,
)


def clear_profile_env(monkeypatch, profile_file: Path | None = None) -> None:
    """Isolate a test from the host's real environment and opt-in file."""
    monkeypatch.delenv("LACLAUGPT_RUNTIME_PROFILE", raising=False)
    monkeypatch.delenv("LACLAUGPT_PROFILE", raising=False)
    monkeypatch.setenv(
        "LACLAUGPT_RUNTIME_PROFILE_FILE", str(profile_file or Path("/nonexistent/profile"))
    )


def test_laskin_is_the_default(monkeypatch):
    clear_profile_env(monkeypatch)

    profile = resolve_profile()

    assert profile.name == "laskin"
    assert profile.always_on is True
    assert profile.cloud_allowed is False
    assert profile.capabilities == frozenset({"text"})


def test_the_deployment_value_resolves_to_laskin_instead_of_raising(monkeypatch):
    """The live env sets LACLAUGPT_PROFILE=linux-server-distributed. Reading it must not break."""
    clear_profile_env(monkeypatch)

    assert get_profile("linux-server-distributed").name == "laskin"
    # And the runtime variable accepts the same alias, for an operator who passes it through.
    monkeypatch.setenv("LACLAUGPT_RUNTIME_PROFILE", "linux-server-distributed")
    assert resolve_profile().name == "laskin"


def test_the_runtime_variable_does_not_hijack_the_deployment_variable(monkeypatch):
    """LACLAUGPT_PROFILE keeps meaning what config.py says it means."""
    clear_profile_env(monkeypatch)
    monkeypatch.setenv("LACLAUGPT_PROFILE", "linux-server-distributed")

    assert resolve_profile().name == "laskin"  # default, not a parse of that variable
    with pytest.raises(ProfileError, match="unknown runtime profile"):
        get_profile("totally-unknown")


def test_an_explicit_argument_beats_the_environment(monkeypatch):
    clear_profile_env(monkeypatch)
    monkeypatch.setenv("LACLAUGPT_RUNTIME_PROFILE", "roihu")

    assert resolve_profile("localhost").name == "localhost"


def test_the_environment_beats_the_persisted_file(monkeypatch, tmp_path: Path):
    clear_profile_env(monkeypatch, tmp_path / "profile")
    persist_profile("localhost")
    monkeypatch.setenv("LACLAUGPT_RUNTIME_PROFILE", "roihu")

    assert resolve_profile().name == "roihu"


def test_the_persisted_file_is_used_when_the_environment_is_silent(monkeypatch, tmp_path: Path):
    clear_profile_env(monkeypatch, tmp_path / "profile")
    path = persist_profile("localhost")

    assert read_persisted_profile() == "localhost"
    assert resolve_profile().name == "localhost"
    assert path.read_text(encoding="utf-8").strip() == "localhost"


def test_an_unknown_persisted_profile_raises_rather_than_falling_back(monkeypatch, tmp_path: Path):
    target = tmp_path / "profile"
    target.write_text("laskinn\n", encoding="utf-8")
    clear_profile_env(monkeypatch, target)

    with pytest.raises(ProfileError, match="unknown runtime profile 'laskinn'"):
        resolve_profile()


def test_an_unknown_profile_lists_the_known_ones():
    with pytest.raises(ProfileError) as excinfo:
        get_profile("desktop")

    assert "laskin" in str(excinfo.value) and "roihu" in str(excinfo.value)


def test_only_roihu_may_run_frame_and_video_steps():
    LASKIN.require("text")
    LOCALHOST.require("text")
    ROIHU.require("video")
    ROIHU.require("frame")

    for profile in (LASKIN, LOCALHOST):
        with pytest.raises(UnsupportedModalityError, match="Roihu-only"):
            profile.require("video")
        with pytest.raises(UnsupportedModalityError, match="Roihu-only"):
            profile.require("frame")


def test_the_localhost_models_are_the_ones_the_issue_names(monkeypatch):
    monkeypatch.delenv("LACLAUGPT_ROIHU_TEXT_MODEL", raising=False)

    assert LOCALHOST.model_for("step0") == "clef:27b-cloud"
    assert LOCALHOST.model_for("summary") == "gemma4:31b-cloud"
    assert LOCALHOST.model_for("laclau") == "gemma4:31b-cloud"
    assert LOCALHOST.default_model == "gemma4:31b-cloud"
    # The one permitted local model is documented, not silently swapped in.
    assert LOCALHOST_LOCAL_MODEL == "gemma4:e4b"
    assert "gemma4:e4b" not in LOCALHOST.models.values()


def test_laskin_keeps_the_models_already_in_use():
    assert LASKIN.model_for("summary") == "gemma4:12b"
    assert LASKIN.model_for("laclau") == "gemma4:12b"
    assert LASKIN.model_for("step0") == "d3:4b"


def test_a_roihu_model_is_required_from_the_environment_not_invented(monkeypatch):
    monkeypatch.delenv("LACLAUGPT_ROIHU_TEXT_MODEL", raising=False)
    monkeypatch.delenv("LACLAUGPT_ROIHU_VIDEO_MODEL", raising=False)

    assert missing_requirements(ROIHU) == [
        "LACLAUGPT_ROIHU_TEXT_MODEL",
        "LACLAUGPT_ROIHU_VIDEO_MODEL",
    ]
    with pytest.raises(ProfileError, match="LACLAUGPT_ROIHU_VIDEO_MODEL"):
        ROIHU.model_for("video")

    monkeypatch.setenv("LACLAUGPT_ROIHU_VIDEO_MODEL", "some-vllm-video-model")
    assert ROIHU.model_for("video") == "some-vllm-video-model"
    assert missing_requirements(ROIHU) == ["LACLAUGPT_ROIHU_TEXT_MODEL"]


def test_describe_names_the_profile_and_its_models(monkeypatch):
    monkeypatch.delenv("LACLAUGPT_ROIHU_TEXT_MODEL", raising=False)
    text = describe(get_profile("localhost"))

    assert "runtime profile: localhost" in text
    assert "clef:27b-cloud" in text
    assert "cloud allowed: yes" in text


def test_the_profile_file_location_can_be_overridden(monkeypatch, tmp_path: Path):
    custom = tmp_path / "nested" / "profile"
    monkeypatch.setenv("LACLAUGPT_RUNTIME_PROFILE_FILE", str(custom))

    assert profile_file() == custom
    persist_profile("roihu")
    assert custom.read_text(encoding="utf-8").strip() == "roihu"
