"""Synthetic technical acceptance for the minimal December contract."""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "analysis"))

from analysis.core_output import FIELDS, VERSION, parse_output  # noqa: E402

from run import run  # noqa: E402


def fake_model(prompt, content):
    phase = "discourse_theory" if "Laclau and Mouffe" in prompt else "multimodality"
    return json.dumps(
        {
            "analysis": "Synthetic political source description. " * 8,
            "limitations": ["Only supplied material available."],
            **{key: [] for key in FIELDS[phase]},
        }
    )


@pytest.mark.parametrize("project", ["ai26", "ep24"])
def test_two_phases_store_structured_output(tmp_path, project):
    result = run(
        [{"source_id": "invented", "project_id": project, "text": "Synthetic claim"}],
        analyze=fake_model,
        workdir=tmp_path,
        config={"structured_core": True},
    )
    assert result["failures"] == []
    assert result["ran"] == ["phase_1", "phase_2"]
    for phase, step, kind in [
        ("phase_1", "social_semiotics", "multimodality"),
        ("phase_2", "discourse_analysis", "discourse_theory"),
    ]:
        with sqlite3.connect(tmp_path / VERSION / f"{phase}.sqlite3") as db:
            row = db.execute("SELECT output FROM step_results WHERE step=?", (step,)).fetchone()
        output = json.loads(row[0])
        assert output["schema_version"] == VERSION
        assert output["review_status"] == "provisional"
        assert set(output["structured"]) == {*FIELDS[kind], "limitations"}
    assert not (tmp_path / VERSION / "phase_3").exists()


@pytest.mark.parametrize("raw", ["not JSON", "{}", '{"analysis": "x"}'])
def test_invalid_output_refused(raw):
    with pytest.raises(ValueError):
        parse_output("multimodality", raw)


def test_resume_does_not_repeat_model_calls(tmp_path):
    items = [{"source_id": "invented", "project_id": "ai26", "text": "Synthetic claim"}]
    config = {"structured_core": True}
    assert not run(items, analyze=fake_model, workdir=tmp_path, config=config)["failures"]

    def must_not_call(*args):
        raise AssertionError("completed step repeated")

    assert not run(items, analyze=must_not_call, workdir=tmp_path, config=config)["failures"]


def test_structured_phase1_reaches_phase2(tmp_path):
    def model(prompt, content):
        if "Laclau and Mouffe" in prompt:
            assert "STRUCTURED PHASE 1:" in content
            assert "representation" in content
        return fake_model(prompt, content)

    result = run(
        [{"source_id": "invented", "project_id": "ai26", "text": "Synthetic claim"}],
        analyze=model,
        workdir=tmp_path,
        config={"structured_core": True},
    )
    assert not result["failures"]
