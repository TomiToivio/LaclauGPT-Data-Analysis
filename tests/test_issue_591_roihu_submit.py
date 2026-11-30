"""The one-command Roihu submitter: guards, dry run and duplicate refusal (issue #591).

Everything here runs offline. ``sbatch`` and ``squeue`` are stubbed binaries on a temporary PATH,
so the assertions are about the script's decisions, not about CSC being reachable.
"""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "roihu" / "roihu_submit_ai26_all.sh"


def _write_env(tmp_path: Path, **overrides: str) -> Path:
    values = {
        "LACLAUGPT_PRIVATE_CONFIG_DIR": str(tmp_path / "private"),
        "LACLAUGPT_RUN_ID": "roihu-test-unit",
        "LACLAUGPT_MONGODB_URI": "mongodb://example.invalid:27017/synthetic",
        "LACLAUGPT_REDIS_URL": "redis://example.invalid:6379/0",
        "LACLAUGPT_PROJECT_ID": "ai26",
        "LACLAUGPT_ROIHU_VENV": str(tmp_path / "venv"),
    }
    values.update(overrides)
    private = Path(values["LACLAUGPT_PRIVATE_CONFIG_DIR"])
    private.mkdir(parents=True, exist_ok=True)
    for name in ("run-manifest.json", "analysis.json", "codebook.json"):
        (private / name).write_text("{}\n")
    venv_python = Path(values["LACLAUGPT_ROIHU_VENV"]) / "bin" / "python"
    venv_python.parent.mkdir(parents=True, exist_ok=True)
    venv_python.write_text("#!/bin/sh\nexit 0\n")
    venv_python.chmod(venv_python.stat().st_mode | stat.S_IEXEC)
    path = tmp_path / "roihu.env"
    path.write_text("\n".join(f"{key}={value}" for key, value in values.items()) + "\n")
    path.chmod(0o600)
    return path


def _run(
    env_file: Path, *args: str, path_prepend: Path | None = None
) -> subprocess.CompletedProcess:
    environment = dict(os.environ)
    environment.pop("LACLAUGPT_S3_BUCKET", None)
    if path_prepend is not None:
        environment["PATH"] = f"{path_prepend}:{environment['PATH']}"
    return subprocess.run(
        ["bash", str(SCRIPT), "--env-file", str(env_file), *args],
        capture_output=True,
        text=True,
        env=environment,
        timeout=120,
    )


def _stub(tmp_path: Path, name: str, body: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    path = bin_dir / name
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)
    return bin_dir


def test_dry_run_prints_the_plan_and_submits_nothing(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path)
    result = _run(env_file, "--dry-run", "--concurrency", "2", "--tasks", "4")
    assert result.returncode == 0, result.stderr
    assert "AI26 → Roihu submission plan" in result.stdout
    assert "submitted job" not in result.stdout
    assert "dry run: nothing submitted" in result.stdout


def test_a_non_ai26_project_is_refused(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, LACLAUGPT_PROJECT_ID="ep24")
    result = _run(env_file, "--dry-run")
    assert result.returncode == 2
    assert "only AI26" in result.stderr


def test_a_shared_run_id_needs_the_production_flag(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path, LACLAUGPT_RUN_ID="ai26-distributed-001")
    refused = _run(env_file, "--dry-run")
    assert refused.returncode == 2
    assert "--production" in refused.stderr
    allowed = _run(env_file, "--dry-run", "--production")
    assert allowed.returncode == 0, allowed.stderr


def test_text_only_does_not_require_allas(tmp_path: Path) -> None:
    """No S3 variable is set and the dry run still plans (issue #491 removed the dependency)."""
    env_file = _write_env(tmp_path)
    result = _run(env_file, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "no Allas/S3 required" in result.stdout


def test_existing_worker_jobs_are_refused_without_force(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path)
    bin_dir = _stub(tmp_path, "squeue", 'echo "ai26-analysis-roihu-te"; echo "other-job"')
    # The duplicate guard only runs on a real submission, so stand in for sbatch too.
    _stub(tmp_path, "sbatch", 'echo "12345"')
    result = _run(env_file, path_prepend=bin_dir)
    assert result.returncode == 3, (result.stdout, result.stderr)
    assert "already queued" in result.stderr

    forced = _run(env_file, "--force", path_prepend=bin_dir)
    assert forced.returncode == 0, forced.stderr
    assert "submitted job 12345" in forced.stdout


def test_the_worker_template_is_submitted_per_job(tmp_path: Path) -> None:
    env_file = _write_env(tmp_path)
    bin_dir = _stub(tmp_path, "squeue", "true")
    _stub(tmp_path, "sbatch", 'echo "$@" >> "' + str(tmp_path / "sbatch.args") + '"; echo "999"')
    result = _run(
        env_file,
        "--concurrency",
        "2",
        "--tasks",
        "3",
        "--partition",
        "gpumedium",
        path_prepend=bin_dir,
    )
    assert result.returncode == 0, result.stderr
    calls = (tmp_path / "sbatch.args").read_text().splitlines()
    assert len(calls) == 2, calls
    assert all("ai26_worker.sbatch.example" in call for call in calls)
