"""The synthetic walkthrough runs and keeps its documented shape (issue #1001).

The example is the one place a researcher can see all phases execute without a model. If it stops
matching its own README — different artefacts, a different record count, or an empty corpus that
starts failing — this test fails before the README misleads anyone.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples" / "synthetic_walkthrough" / "run_walkthrough.py"


def load_example():
    spec = importlib.util.spec_from_file_location("synthetic_walkthrough", EXAMPLE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["synthetic_walkthrough"] = module
    spec.loader.exec_module(module)
    return module


def test_walkthrough_runs_every_phase_and_writes_its_artefacts(tmp_path, capsys):
    module = load_example()
    workdir = tmp_path / "walkthrough"

    assert module.main(["--workdir", str(workdir)]) == 0

    assert (workdir / "phase_1.sqlite3").is_file()
    assert (workdir / "phase_2.sqlite3").is_file()
    assert (workdir / "phase_3" / "dna.json").is_file()
    printed = capsys.readouterr().out
    assert "records reaching an analysis: 2/2" in printed
    assert "empty corpus: documents=0 failures=[]" in printed


def test_walkthrough_records_are_synthetic_and_traceable(tmp_path):
    module = load_example()
    assert all(item["source_id"].startswith("synthetic-") for item in module.ITEMS)

    import sqlite3

    workdir = tmp_path / "walkthrough"
    assert module.main(["--workdir", str(workdir)]) == 0

    connection = sqlite3.connect(workdir / "phase_1.sqlite3")
    try:
        rows = connection.execute(
            "select source_id, step, status from step_results order by source_id, step"
        ).fetchall()
    finally:
        connection.close()

    steps_by_source: dict[str, set[str]] = {}
    for source_id, step, _status in rows:
        steps_by_source.setdefault(source_id, set()).add(step)
    assert steps_by_source["synthetic-complete"] == {
        "preprocess",
        "multimodal_analysis",
        "video_analysis",
        "social_semiotics",
        "postprocess",
    }

    graph = json.loads((workdir / "phase_3" / "dna.json").read_text(encoding="utf-8"))
    assert graph["declared_signifiers"] == ["artificial intelligence", "efficiency"]
