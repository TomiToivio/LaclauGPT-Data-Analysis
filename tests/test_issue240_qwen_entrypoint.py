"""#240 — the documented NooPunk Qwen Cloud entry point must actually run.

The wrapper's `--model qwen` used to stop at a refusal that told the operator to run
`analysis/run.py` by hand, with the credential assembled from memory. Two measured
failures came out of that gap:

1. **A 401 that looks like a code bug.** `analysis/run.py` reads
   `LACLAUGPT_VIDEO_API_KEY`, then `LACLAUGPT_LLM_API_KEY`, then
   `DASHSCOPE_API_KEY`. On this host the `DASHSCOPE_*` pair is a different
   workspace: its key answers `HTTP 401 Unauthorized` on every item. A run that
   exports neither of the `LACLAUGPT_*` names therefore fails per document, after
   paying for the preprocess step, with a message that names neither the variable
   nor the fix.
2. **An entry point nobody could reproduce.** "Run analysis/run.py with the Qwen
   environment" is a sentence, not a command: the items file, the workdir and the
   credential's spelling were all left to the operator.

These tests pin the wrapper that closes both: it resolves one credential *pair*,
exports it under every name the adapter consults, and runs the harness. The hosted
endpoint is never called — a fake harness records the environment it received, which
is the property that was missing and is therefore the property that is tested.

Run: python -m pytest tests/test_issue240_qwen_entrypoint.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "scripts" / "run_ai26_noopunk_analysis.sh"

#: Not credentials: fixed sentinels standing in for the two variable families, so a
#: test can prove *which* pair the wrapper chose without a real key existing.
QWEN_KEY = "fake-qwencloud-pair"
DASHSCOPE_KEY = "fake-dashscope-pair"


# --------------------------------------------------------------------------- #
# The mapping from corpus record to analysis item
# --------------------------------------------------------------------------- #
def _record(**overrides):
    document = {
        "source_url": "https://example.org/item/1",
        "project_id": "ai26",
        "content": {
            "text": "x" * 900,
            "title": "A title",
            "language": "fi",
            "media_references": [],
        },
        "source": {"platform": "rss", "language": "fi"},
    }
    document.update(overrides)
    return document


def _item(source_id="https://example.org/a"):
    return {"source_id": source_id, "project_id": "ai26", "text": "x" * 500}


def test_items_maps_a_canonical_record_to_the_documented_item_shape():
    from laclaugpt_data_analysis.ai26_items import item_from_record

    item = item_from_record(_record())
    assert item is not None
    assert item["source_id"] == "https://example.org/item/1"
    assert item["project_id"] == "ai26"
    assert item["text"] == "x" * 900
    assert item["title"] == "A title"
    assert item["language"] == "fi"


def test_items_skips_what_the_item_schema_cannot_honestly_carry():
    from laclaugpt_data_analysis.ai26_items import item_from_record

    # No stable identity: the analysis store keys on source_id.
    assert item_from_record(_record(source_url="")) is None
    # A stub is not analysis material.
    assert item_from_record(_record(content={"text": "short", "media_references": []})) is None
    # Media references are Mongo references, not the local paths SourceItem wants;
    # including the item would claim media the run cannot read.
    assert (
        item_from_record(
            _record(content={"text": "x" * 900, "media_references": [{"ref": "s3://b/k"}]})
        )
        is None
    )
    # Too long to be one item; skipped rather than truncated, because `text` is the
    # source's own words.
    assert item_from_record(_record(content={"text": "x" * 50_000, "media_references": []})) is None


def test_items_builds_a_bounded_deduplicated_batch():
    from laclaugpt_data_analysis.ai26_items import build_items

    documents = [
        _record(source_url="https://example.org/a"),
        _record(source_url="https://example.org/a"),  # re-collected: same item
        _record(source_url="https://example.org/b"),
        _record(source_url="https://example.org/c"),
    ]
    items = build_items(documents, limit=2)
    assert [item["source_id"] for item in items] == [
        "https://example.org/a",
        "https://example.org/b",
    ]


# --------------------------------------------------------------------------- #
# The wrapper that runs the harness
# --------------------------------------------------------------------------- #
FAKE_HARNESS = """
import json, os, sys
from pathlib import Path

record = {
    "argv": sys.argv[1:],
    "env": {
        name: os.environ.get(name, "")
        for name in (
            "LACLAUGPT_LLM_BASE_URL",
            "LACLAUGPT_VIDEO_BASE_URL",
            "LACLAUGPT_LLM_API_KEY",
            "LACLAUGPT_VIDEO_API_KEY",
            "LACLAUGPT_LLM_MODEL",
            "LACLAUGPT_VIDEO_MODEL",
            "LLM_BASE_URL",
            "LLM_MODEL",
        )
    },
}
Path(os.environ["FAKE_HARNESS_OUT"]).write_text(json.dumps(record))
print("fake harness ran")
"""


def _env_file(
    tmp_path: Path, *, with_qwen_pair: bool = True, with_dashscope_pair: bool = True
) -> Path:
    lines = [
        "LACLAUGPT_RUN_ID=ai26-noopunk-test",
        "LACLAUGPT_MONGODB_URI=mongodb://localhost:27017/",
        "LACLAUGPT_REDIS_URL=redis://localhost:6379/0",
        "LACLAUGPT_S3_BUCKET=test-bucket",
        "LACLAUGPT_LLM_ENDPOINT=http://127.0.0.1:11434",
    ]
    if with_qwen_pair:
        lines += [
            "LACLAUGPT_QWENCLOUD_BASE_URL=https://qwen.example.test/compatible-mode/v1",
            f"LACLAUGPT_QWENCLOUD_API_KEY={QWEN_KEY}",
            "LACLAUGPT_QWENCLOUD_MODEL=qwen3.8-flash",
        ]
    if with_dashscope_pair:
        lines += [
            "DASHSCOPE_BASE_URL=https://dashscope.example.test/compatible-mode/v1",
            f"DASHSCOPE_API_KEY={DASHSCOPE_KEY}",
        ]
    path = tmp_path / "noopunk.env"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _run_wrapper(args, env_file: Path, tmp_path: Path, extra_env: dict[str, str] | None = None):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", str(tmp_path)),
        "LACLAUGPT_ENV_FILE": str(env_file),
        "LACLAUGPT_AI26_ANALYSIS_LOCK": str(tmp_path / "analysis.lock"),
        "LACLAUGPT_PYTHON": sys.executable,
        "LACLAUGPT_PRIVATE_CONFIG_DIR": str(tmp_path),
    }
    env.update(extra_env or {})
    return subprocess.run(
        ["bash", str(WRAPPER), *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(ROOT),
        timeout=120,
    )


@pytest.fixture()
def harness(tmp_path: Path) -> tuple[Path, Path]:
    script = tmp_path / "fake_run.py"
    script.write_text(FAKE_HARNESS, encoding="utf-8")
    out = tmp_path / "harness_record.json"
    return script, out


def _run_qwen(tmp_path, harness, *, env_file=None):
    script, out = harness
    items = tmp_path / "items.json"
    items.write_text(json.dumps([_item()]), encoding="utf-8")
    workdir = tmp_path / "w"
    result = _run_wrapper(
        [
            "--model",
            "qwen",
            "--max-tasks",
            "1",
            "--items",
            str(items),
            "--workdir",
            str(workdir),
        ],
        env_file or _env_file(tmp_path),
        tmp_path,
        {"LACLAUGPT_NOOPUNK_RUN_PY": str(script), "FAKE_HARNESS_OUT": str(out)},
    )
    return result, out, items, workdir


def test_qwen_the_pair_reaches_the_harness_under_every_name_the_adapter_reads(tmp_path, harness):
    """The adapter reads VIDEO_* first, so a half-exported pair is a 401 waiting."""
    result, out, items, workdir = _run_qwen(tmp_path, harness)

    assert result.returncode == 0, result.stderr
    record = json.loads(out.read_text())
    seen = record["env"]
    # The Qwen Cloud pair wins over the DASHSCOPE pair: never mix the halves.
    assert seen["LACLAUGPT_LLM_BASE_URL"] == "https://qwen.example.test/compatible-mode/v1"
    assert seen["LACLAUGPT_LLM_API_KEY"] == QWEN_KEY
    # ... and it is exported under every name the adapter consults.
    assert seen["LACLAUGPT_VIDEO_BASE_URL"] == seen["LACLAUGPT_LLM_BASE_URL"]
    assert seen["LACLAUGPT_VIDEO_API_KEY"] == seen["LACLAUGPT_LLM_API_KEY"]
    assert seen["LACLAUGPT_LLM_MODEL"] == "qwen3.8-flash"
    assert seen["LACLAUGPT_VIDEO_MODEL"] == "qwen3.8-flash"
    assert seen["LLM_BASE_URL"] == seen["LACLAUGPT_LLM_BASE_URL"]
    assert seen["LLM_MODEL"] == "qwen3.8-flash"
    # The harness is invoked the way analysis/run.py documents, and the operational run names the
    # phases it is allowed to run so the AI26 pipeline stops before the optional phase 3 (#745).
    assert record["argv"] == [
        "--items",
        str(items),
        "--workdir",
        str(workdir),
        "--phases",
        "phase_1,phase_2",
    ]


def test_qwen_prefers_the_qwencloud_pair_when_both_families_are_configured(tmp_path, harness):
    """Two pairs on one host is the measured cause of the 401; the Qwen pair wins."""
    result, out, _, _ = _run_qwen(tmp_path, harness)

    assert result.returncode == 0, result.stderr
    seen = json.loads(out.read_text())["env"]
    assert "qwen.example.test" in seen["LACLAUGPT_LLM_BASE_URL"]
    assert seen["LACLAUGPT_LLM_API_KEY"] == QWEN_KEY
    assert "LACLAUGPT_QWENCLOUD_API_KEY" in result.stderr


def test_qwen_falls_back_to_the_dashscope_pair_when_it_is_the_only_complete_one(tmp_path, harness):
    result, out, _, _ = _run_qwen(
        tmp_path, harness, env_file=_env_file(tmp_path, with_qwen_pair=False)
    )

    assert result.returncode == 0, result.stderr
    seen = json.loads(out.read_text())["env"]
    assert seen["LACLAUGPT_LLM_BASE_URL"] == "https://dashscope.example.test/compatible-mode/v1"
    assert seen["LACLAUGPT_LLM_API_KEY"] == DASHSCOPE_KEY


def test_qwen_warns_when_the_pair_is_mixed_across_families(tmp_path, harness):
    """A working mix is announced rather than silently relied on."""
    env_file = _env_file(tmp_path, with_qwen_pair=False, with_dashscope_pair=False)
    env_file.write_text(
        env_file.read_text()
        + "LACLAUGPT_QWENCLOUD_BASE_URL=https://qwen.example.test/compatible-mode/v1\n"
        + "DASHSCOPE_API_KEY=fake-dashscope-only-key\n",
        encoding="utf-8",
    )

    result, out, _, _ = _run_qwen(tmp_path, harness, env_file=env_file)

    assert result.returncode == 0, result.stderr
    assert "WARNING" in result.stderr
    assert (
        "comes from LACLAUGPT_QWENCLOUD_BASE_URL and the key from DASHSCOPE_API_KEY"
        in result.stderr
    )
    seen = json.loads(out.read_text())["env"]
    assert seen["LACLAUGPT_LLM_BASE_URL"] == "https://qwen.example.test/compatible-mode/v1"
    assert seen["LACLAUGPT_LLM_API_KEY"] == "fake-dashscope-only-key"


def test_qwen_without_a_credential_fails_before_the_harness_runs(tmp_path, harness):
    env_file = _env_file(tmp_path, with_qwen_pair=False, with_dashscope_pair=False)
    env_file.write_text(
        env_file.read_text()
        + "LACLAUGPT_QWENCLOUD_BASE_URL=https://qwen.example.test/compatible-mode/v1\n",
        encoding="utf-8",
    )

    result, out, _, _ = _run_qwen(tmp_path, harness, env_file=env_file)

    assert result.returncode != 0
    assert "Qwen Cloud API key missing" in result.stderr
    assert not out.exists(), "the harness must not run without a credential"


def test_qwen_fails_closed_when_the_key_is_present_but_the_base_url_is_not(tmp_path, harness):
    """Resolving the halves independently must not let either one hide the other."""
    env_file = _env_file(tmp_path, with_qwen_pair=False, with_dashscope_pair=False)
    env_file.write_text(
        env_file.read_text() + f"LACLAUGPT_QWENCLOUD_API_KEY={QWEN_KEY}\n", encoding="utf-8"
    )

    result, out, _, _ = _run_qwen(tmp_path, harness, env_file=env_file)

    assert result.returncode != 0
    assert "Qwen Cloud base URL missing" in result.stderr
    assert not out.exists()


def test_qwen_dry_run_names_the_pair_and_claims_no_work(tmp_path, harness):
    script, out = harness
    result = _run_wrapper(
        ["--model", "qwen", "--max-tasks", "1", "--dry-run"],
        _env_file(tmp_path),
        tmp_path,
        {"LACLAUGPT_NOOPUNK_RUN_PY": str(script), "FAKE_HARNESS_OUT": str(out)},
    )

    assert result.returncode == 0, result.stderr
    assert (
        "provider-pair: LACLAUGPT_QWENCLOUD_BASE_URL + LACLAUGPT_QWENCLOUD_API_KEY" in result.stdout
    )
    assert "analysis/run.py" in result.stdout
    assert "no work claimed" in result.stdout
    assert QWEN_KEY not in result.stdout + result.stderr, "never print the credential"
    assert not out.exists()


def test_ollama_modes_stay_refused_so_a_worker_run_cannot_pass_for_analysis(tmp_path, harness):
    """The distributed worker is Ollama-protocol; keeping it out is the contract."""
    script, out = harness
    for mode in ("local", "cloud"):
        result = _run_wrapper(
            ["--model", mode, "--dry-run"],
            _env_file(tmp_path),
            tmp_path,
            {"LACLAUGPT_NOOPUNK_RUN_PY": str(script), "FAKE_HARNESS_OUT": str(out)},
        )
        assert result.returncode != 0
        assert "legacy Ollama plumbing" in result.stderr
    assert not out.exists()


def test_default_workdir_lives_under_the_ignored_data_tree():
    text = WRAPPER.read_text(encoding="utf-8")
    assert "data/analysis/noopunk-" in text
    assert "LACLAUGPT_NOOPUNK_RUN_PY" in text
