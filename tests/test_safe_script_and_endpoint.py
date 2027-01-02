"""Offline checks for generated import scripts and decision endpoints."""

import hashlib
import importlib
import json
import subprocess
from pathlib import Path

import pytest

from laclaugpt_data_analysis.llm.decision import OllamaDecisionProvider


@pytest.mark.parametrize("host", ["ollama.com", "api.ollama.com", "API.OLLAMA.COM."])
def test_cloud_host_is_rejected(host: str) -> None:
    with pytest.raises(ValueError, match="cloud decision"):
        OllamaDecisionProvider(host)


def test_hostname_boundary() -> None:
    assert OllamaDecisionProvider("localollama.com").host == "http://localollama.com"


@pytest.mark.parametrize("tree", ["src", "vendor"])
def test_import_uses_runtime_credential(tree: str, tmp_path: Path, monkeypatch) -> None:
    module = importlib.import_module(f"laclaugpt_data_analysis.pipelines.ep24.{tree}.ep24_dna")
    path = tmp_path / "import.R"
    marker = "synthetic-only"
    monkeypatch.setenv("RDNA_CODER_PASSWORD", marker)
    with pytest.raises(ValueError, match="RDNA_CODER_PASSWORD"):
        module.write_rdna_import_script("events.csv", path, coder_password=marker)
    assert not path.exists()
    module.write_rdna_import_script("events.csv", path)
    script = path.read_text(encoding="utf-8")
    assert marker not in script
    assert 'coderPassword = Sys.getenv("RDNA_CODER_PASSWORD", unset = "")' in script


def test_runtime_patch_reproduces_both_imports(tmp_path: Path) -> None:
    """Verify the pinned upstream bytes in isolation and replay the recorded change."""
    root = Path(__file__).resolve().parents[1]
    pipeline = root / "src/laclaugpt_data_analysis/pipelines/ep24"
    provenance = json.loads((pipeline / "PROVENANCE.json").read_text(encoding="utf-8"))
    name = "ep24_dna.py"
    entry = provenance["files"][name]
    patch = root / entry["local_patch"]
    copy = tmp_path / name
    copy.write_bytes((pipeline / "src" / name).read_bytes())
    subprocess.run(["git", "apply", "--reverse", patch], cwd=tmp_path, check=True)
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == entry["upstream_sha256"]
    subprocess.run(["git", "apply", patch], cwd=tmp_path, check=True)
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == entry["sha256"]
    for tree in ("src", "vendor"):
        assert copy.read_bytes() == (pipeline / tree / name).read_bytes()
