"""Offline snapshot and historical launcher tests with throwaway Git repositories."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(path, *args):
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(path),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=test@example.invalid",
            *args,
        ],
        text=True,
    ).strip()


def init(path):
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "sample.py").write_text("value = 1\n")
    git(path, "add", ".")
    git(path, "commit", "-qm", "fixture")
    return git(path, "rev-parse", "HEAD")


def test_only_full_commit_objects_can_supply_snapshot(tmp_path):
    source = tmp_path / "source"
    dest = tmp_path / "dest"
    sha = init(source)

    def vendor(ref):
        return subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/vendor_pipeline.py"),
                "--source",
                str(source),
                "--ref",
                ref,
                "--dest",
                str(dest),
                "--pipeline-id",
                "fixture",
            ],
            check=False,
        ).returncode

    for ref in ("main", "HEAD", sha[:10], "0" * 40, git(source, "rev-parse", "HEAD^{tree}")):
        assert vendor(ref) == 2
        assert not dest.exists()
    (source / "sample.py").write_text("value = 2\n")
    assert vendor(sha) == 0
    receipt = json.loads((dest / "PROVENANCE.json").read_text())
    assert receipt["source_ref"] == sha
    original = b"value = 1\n"
    assert (dest / "src/sample.py").read_bytes() == original
    assert receipt["files"]["sample.py"]["sha256"] == hashlib.sha256(original).hexdigest()


def test_launcher_rejects_drift_before_running_a_stage(tmp_path):
    root = tmp_path / "parent"
    init(root)
    script = root / "scripts/analysis_pipeline.py"
    script.parent.mkdir()
    script.write_bytes((ROOT / "scripts/analysis_pipeline.py").read_bytes())
    child = root / "external/ep24-legacy"
    init(child)
    stage = child / "puhti_preprocess.py"
    stage.write_text("raise SystemExit(17)\n")
    git(child, "add", ".")
    git(child, "commit", "-qm", "stage")
    pin = git(child, "rev-parse", "HEAD")
    git(root, "update-index", "--add", "--cacheinfo", f"160000,{pin},external/ep24-legacy")
    git(root, "commit", "-qm", "pin")

    def invoke(action):
        return subprocess.run(
            [
                sys.executable,
                str(script),
                action,
                "--pipeline",
                "ep24-legacy",
                "--step",
                "preprocess",
                "--",
                "--help",
            ],
            check=False,
        ).returncode

    assert invoke("verify") == 0
    assert invoke("run") == 17
    stage.write_text("raise SystemExit(19)\n")
    assert invoke("run") == 2
    git(child, "commit", "-qam", "different revision")
    assert invoke("verify") == 2
    assert invoke("run") == 2
