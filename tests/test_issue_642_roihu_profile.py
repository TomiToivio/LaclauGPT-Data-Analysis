"""Roihu profile remains opt-in and uses the EP24 model contract."""

import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis import roihu_profile
from laclaugpt_data_analysis.llm.base import ChatRequest
from laclaugpt_data_analysis.llm.ollama import resolve_endpoint
from laclaugpt_data_analysis.llm.roihu_video import RoihuVideoProvider


def test_default_model_selection_unchanged(monkeypatch):
    monkeypatch.delenv("LACLAUGPT_PROFILE", raising=False)
    assert roihu_profile.model_for("summary", "gemma4:12b") == "gemma4:12b"
    roihu_profile.validate_run("production")


def test_roihu_isolated_and_model_mapping(monkeypatch):
    monkeypatch.setenv("LACLAUGPT_PROFILE", roihu_profile.PROFILE)
    monkeypatch.setenv("LLM_MODE", "local")
    monkeypatch.setenv("LACLAUGPT_LLM_MODE", "local-ollama")
    monkeypatch.setenv("LACLAUGPT_LLM_MODEL", roihu_profile.DISCOURSE)
    assert roihu_profile.model_for("summary", "default") == "qwen3:8b"
    assert roihu_profile.model_for("video", "default") == "Qwen/Qwen3-VL-8B-Instruct"
    assert resolve_endpoint(roihu_profile.FRAME) == ("local", "qwen3-vl:8b")
    roihu_profile.validate_run("roihu-test-fixture")
    with pytest.raises(ValueError, match="isolated"):
        roihu_profile.validate_run("production")


def test_native_video_bridge_sends_original_video_and_schema(monkeypatch, tmp_path):
    monkeypatch.setenv("LACLAUGPT_ROIHU_VIDEO_LAUNCHER", "/fake/launcher")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"synthetic")

    def launch(args, **kwargs):
        request = json.loads(Path(args[1]).read_text())
        assert request["video"] == str(video)
        assert request["schema"] == {"type": "object"}
        Path(args[2]).write_text(json.dumps({"text": "{}", "finish_reason": "stop"}))

    monkeypatch.setattr("laclaugpt_data_analysis.llm.roihu_video.subprocess.run", launch)
    response = RoihuVideoProvider(video).chat(
        ChatRequest(roihu_profile.VIDEO, "system", "task", schema={"type": "object"})
    )
    assert response.provenance.actual_model == roihu_profile.VIDEO
    assert response.provenance.endpoint == "job-local-vllm"


def test_batch_dry_run_and_production_refusal(tmp_path):
    import os
    import subprocess

    root = Path(__file__).resolve().parents[1]
    for name in ("analysis.json", "codebook.json"):
        (tmp_path / name).write_text("{}")
    env_file = tmp_path / "roihu.env"
    env_file.write_text(
        f"LACLAUGPT_PRIVATE_CONFIG_DIR={tmp_path}\n"
        "LACLAUGPT_RUN_ID=roihu-test-fixture\n"
        "LACLAUGPT_MONGODB_URI=mongodb://unused\n"
        "LACLAUGPT_REDIS_URL=redis://unused\n"
    )
    env_file.chmod(0o600)
    env = {**os.environ, "LACLAUGPT_ENV_FILE": str(env_file), "LACLAUGPT_DRY_RUN": "1"}
    script = root / "scripts/roihu/ai26_ep24_models.sbatch"
    result = subprocess.run(
        ["bash", str(script)], cwd=root, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "Qwen/Qwen3-VL-8B-Instruct" in result.stdout
    env_file.write_text(env_file.read_text().replace("roihu-test-fixture", "production"))
    result = subprocess.run(
        ["bash", str(script)], cwd=root, env=env, capture_output=True, text=True
    )
    assert result.returncode == 2
