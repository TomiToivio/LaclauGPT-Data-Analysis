"""Regression tests for the CodeQL findings closed in this change (analysis).

Two rules, two properties:

* ``py/incomplete-url-substring-sanitization`` — the Ollama Cloud guard compared a
  hostname by substring, so a look-alike host was refused for the wrong reason and a
  subdomain answer depended on where the substring sat. The guard now compares host
  labels.
* ``py/clear-text-storage-sensitive-data`` — the generated rDNA import script embedded
  a coder password. It now reads ``RDNA_CODER_PASSWORD`` from the environment, and a
  password passed in is refused instead of written.

All fixtures are synthetic; no corpus content, credential or host is involved.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from laclaugpt_data_analysis.llm.decision import OllamaDecisionProvider

EP24_ROOT = Path(__file__).resolve().parents[1] / "src/laclaugpt_data_analysis/pipelines/ep24"


def test_ollama_cloud_guard_compares_whole_host_labels():
    with pytest.raises(ValueError, match="cloud decision inference is not allowed"):
        OllamaDecisionProvider(host="https://ollama.com")
    with pytest.raises(ValueError, match="cloud decision inference is not allowed"):
        OllamaDecisionProvider(host="https://api.ollama.com:443")
    with pytest.raises(ValueError, match="cloud decision inference is not allowed"):
        OllamaDecisionProvider(host="https://OLLAMA.com./")

    # A look-alike host is not Ollama Cloud; refusing it would be an accident of
    # substring matching, not a policy.
    provider = OllamaDecisionProvider(host="http://notollama.com:11434")
    assert provider.host == "http://notollama.com:11434"
    local = OllamaDecisionProvider(host="127.0.0.1:11434")
    assert local.host == "http://127.0.0.1:11434"


def load_ep24_dna():
    for tree in ("src", "vendor"):
        path = str(EP24_ROOT / tree)
        if path not in sys.path:
            sys.path.insert(0, path)
    import ep24_dna

    return ep24_dna


def test_generated_rdna_script_reads_the_password_from_the_environment(tmp_path):
    dna = load_ep24_dna()
    events = tmp_path / "events.csv"
    events.write_text("document_id,agreement\nsynthetic-1,1\n", encoding="utf-8")

    script = dna.write_rdna_import_script(events, tmp_path / "import.R")
    text = script.read_text(encoding="utf-8")
    assert 'Sys.getenv("RDNA_CODER_PASSWORD", unset = "")' in text


def test_passing_a_coder_password_is_refused_instead_of_written(tmp_path):
    dna = load_ep24_dna()
    events = tmp_path / "events.csv"
    events.write_text("document_id,agreement\nsynthetic-1,1\n", encoding="utf-8")
    target = tmp_path / "import.R"

    with pytest.raises(ValueError, match="must not be written into generated scripts"):
        dna.write_rdna_import_script(events, target, coder_password="synthetic-not-a-secret")
    assert not target.exists()
