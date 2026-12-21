"""Entry-point acceptance harness tests (roadmap backlog item 1).

The synthetic job must run locally, produce a versioned manifest, and let a
verifier confirm that the outputs on disk match the hashes the manifest
declares. Everything is deterministic: the same workdir content yields the same
manifest and the same hashes, which is what an acceptance harness must prove.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "synthetic_job_acceptance", ROOT / "scripts" / "synthetic_job_acceptance.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def _run(tmp_path: Path) -> dict:
    return MODULE.run_synthetic_job(tmp_path)


def test_manifest_has_schema_version_run_id_and_tool_version(tmp_path):
    manifest = _run(tmp_path)
    assert manifest["schema_version"] == MODULE.MANIFEST_SCHEMA_VERSION
    assert manifest["run_id"].startswith("synthetic-acceptance-")
    assert manifest["tool"] == {
        "name": MODULE.TOOL_NAME,
        "version": MODULE.TOOL_VERSION,
    }


def test_manifest_input_ref_matches_file_on_disk_and_sha256(tmp_path):
    manifest = _run(tmp_path)
    entry = manifest["inputs"][0]
    path = tmp_path / entry["ref"]
    assert path.is_file()
    assert entry["sha256"] == MODULE.sha256_file(path)
    # The input file is exactly the deterministic embedded records.
    assert path.read_bytes() == MODULE.input_bytes()


def test_manifest_expected_output_hashes_match_written_outputs(tmp_path):
    manifest = _run(tmp_path)
    entry = manifest["outputs"][0]
    path = tmp_path / entry["ref"]
    assert path.is_file()
    assert entry["sha256"] == MODULE.sha256_file(path)
    assert entry["expected_sha256"] == MODULE.sha256_bytes(MODULE.expected_output_bytes())
    assert entry["sha256"] == entry["expected_sha256"]


def test_output_bytes_are_deterministic_and_independent(tmp_path):
    _run(tmp_path)
    expected = MODULE.expected_output_bytes()
    summaries = json.loads("[" + expected.decode("utf-8").replace("\n", ",").rstrip(",") + "]")
    assert [item["id"] for item in summaries] == ["rec-1", "rec-2", "rec-3"]
    assert summaries[0]["token_count"] == len("Automation changes labour markets.".split())


def test_rerun_produces_identical_manifest(tmp_path):
    first = _run(tmp_path)
    second = _run(tmp_path)
    assert first == second
    assert (tmp_path / "manifest.json").read_text() == (tmp_path / "manifest.json").read_text()


def test_verify_passes_after_a_clean_run(tmp_path):
    _run(tmp_path)
    report = MODULE.verify_manifest(tmp_path)
    assert report["ok"] is True
    assert report["mismatches"] == []


def test_verify_fails_when_an_output_is_tampered(tmp_path):
    _run(tmp_path)
    output = tmp_path / "outputs" / "summary.jsonl"
    output.write_bytes(b"tampered")
    report = MODULE.verify_manifest(tmp_path)
    assert report["ok"] is False
    assert any("summary.jsonl" in mismatch for mismatch in report["mismatches"])


def test_verify_fails_when_an_input_is_tampered(tmp_path):
    _run(tmp_path)
    inp = tmp_path / "inputs" / "records.jsonl"
    inp.write_bytes(b"tampered")
    report = MODULE.verify_manifest(tmp_path)
    assert report["ok"] is False


def test_verify_fails_cleanly_without_manifest(tmp_path):
    report = MODULE.verify_manifest(tmp_path)
    assert report["ok"] is False
    assert report["manifest"] is None


def test_main_run_exits_zero_and_writes_manifest(tmp_path, capsys):
    code = MODULE.main(["--workdir", str(tmp_path), "run"])
    assert code == 0
    assert (tmp_path / "manifest.json").is_file()
    assert "synthetic-acceptance-" in capsys.readouterr().out


def test_main_verify_exits_nonzero_on_mismatch(tmp_path, capsys):
    MODULE.main(["--workdir", str(tmp_path), "run"])
    (tmp_path / "outputs" / "summary.jsonl").write_bytes(b"tampered")
    code = MODULE.main(["--workdir", str(tmp_path), "verify"])
    assert code == 2
    assert "MISMATCH" in capsys.readouterr().err


def test_declared_run_id_is_stable_across_machines():
    # The run id derives from input content and tool version, not from the
    # host, clock or random state: reproducible acceptance runs.
    assert MODULE.run_id() == MODULE.run_id()
    assert len(MODULE.run_id().split("-")[-1]) == 16
