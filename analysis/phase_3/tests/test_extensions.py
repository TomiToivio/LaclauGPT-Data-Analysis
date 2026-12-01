"""Synthetic examples only: methods, flags, evidence and cross-phase handoff."""

import json
import sqlite3

import pytest
from analysis.phase_3.extensions import __main__, evidence
from analysis.phase_3.extensions.controversy import controversy
from analysis.phase_3.extensions.dna import dna
from analysis.phase_3.extensions.rdf import rdf
from analysis.phase_3.extensions.sna import sna


def test_methods():
    items = [
        evidence.Evidence(source_id="s1", step="preprocess.text", text="Alice supports oversight."),
        evidence.Evidence(source_id="s2", step="preprocess.text", text="Bob opposes oversight."),
    ]

    def code_dna(prompt, text):
        actor, stance, _ = text.split()
        return json.dumps(
            [
                dict(
                    actor=actor,
                    concept="oversight",
                    stance={"supports": "support", "opposes": "oppose"}[stance],
                    quote=text,
                )
            ]
        )

    result = dna.run(items, code_dna)
    assert len(result["statements"]) == 2
    assert result["actor_edges"] == [
        dict(actor="Alice", target="Bob", concept="oversight", agreement=False, disagreement=True)
    ]
    tie = evidence.Evidence(source_id="s3", step="preprocess.text", text="Alice replied to Bob.")
    result = sna.run(
        [tie],
        lambda p, t: json.dumps(
            [dict(actor="Alice", target="Bob", relation="replied to", quote=t)]
        ),
    )
    assert result["degrees"]["Alice"]["out_degree"] == 1
    assert result["degrees"]["Bob"]["in_degree"] == 1
    result = controversy.run(
        items,
        lambda p, t: json.dumps(
            [dict(issue="oversight", actor=t.split()[0], claim=t, mediators=[], quote=t)]
        ),
    )
    assert len(result["oversight"]) == 2


def test_rdf_and_evidence():
    items = [
        evidence.Evidence(source_id="s1", step="preprocess.text", text="Alice"),
        evidence.Evidence(source_id="s1", step="discourse_analysis.analysis", text="ALICE"),
    ]
    graph = rdf.run(items, lambda p, t: json.dumps([dict(label=t, quote=t)]))
    assert "candidateSameLabel" in graph
    assert '"preprocess.text"' in graph and '"discourse_analysis.analysis"' in graph
    with pytest.raises(ValueError, match="quote"):
        rdf.run(items, lambda p, t: '[{"label":"Bob","quote":"Bob"}]')


def test_no_flags_no_io(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "sys.argv",
        [
            "phase3",
            "--phase1-db",
            "missing",
            "--phase2-db",
            "missing",
            "--project",
            "test",
            "--output",
            str(tmp_path / "never"),
        ],
    )
    assert __main__.main() == 0
    assert not (tmp_path / "never").exists()


def test_read_only_project_handoff(tmp_path):
    p1, p2 = tmp_path / "p1.sqlite", tmp_path / "p2.sqlite"
    for path, steps in (
        (
            p1,
            [
                ("preprocess", {"text": "source"}),
                ("postprocess", {}),
                ("social_semiotics", {"analysis": "description"}),
            ],
        ),
        (p2, [("discourse_analysis", {"analysis": "interpretation"})]),
    ):
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE step_results (project_id, source_id, step, status, output)")
            for step, output in steps:
                db.execute(
                    "INSERT INTO step_results VALUES (?, ?, ?, ?, ?)",
                    ("test", "s1", step, "done", json.dumps(output)),
                )
                db.execute(
                    "INSERT INTO step_results VALUES (?, ?, ?, ?, ?)",
                    ("other", "s2", step, "done", json.dumps(output)),
                )
    rows = evidence.read_core(p1, p2, "test")
    assert {row.text for row in rows} == {"source", "description", "interpretation"}
    assert {row.source_id for row in rows} == {"s1"}


def test_only_selected_methods_run_and_fail_independently(monkeypatch, tmp_path):
    item = evidence.Evidence(source_id="s1", step="preprocess.text", text="Alice")
    monkeypatch.setattr(__main__, "read_core", lambda *args: [item])
    monkeypatch.setattr(__main__, "text_model", lambda *args: object())
    monkeypatch.setenv("PHASE3_BASE_URL", "http://localhost:8000/v1")
    monkeypatch.setattr(
        "sys.argv",
        [
            "phase3",
            "--phase1-db",
            "p1",
            "--phase2-db",
            "p2",
            "--project",
            "test",
            "--model",
            "fake",
            "--output",
            str(tmp_path),
            "--dna",
            "--sna",
        ],
    )

    def fail(*args):
        raise ValueError("synthetic failure")

    monkeypatch.setattr(dna, "run", fail)
    monkeypatch.setattr(sna, "run", lambda *args: {"ties": [], "degrees": {}})
    monkeypatch.setattr(controversy, "run", lambda *args: pytest.fail("disabled"))
    monkeypatch.setattr(rdf, "run", lambda *args: pytest.fail("disabled"))
    assert __main__.main() == 1
    assert (tmp_path / "sna.json").is_file()
    assert not (tmp_path / "dna.json").exists()
    assert not (tmp_path / "rdf.nt").exists()


def test_prompt_document_matches_code():
    from hashlib import sha256
    from pathlib import Path

    document = (Path(__file__).resolve().parents[2] / "prompts/PHASE_3_PROMPTS.md").read_text()
    for module in (dna, sna, controversy, rdf):
        assert sha256(module.PROMPT.encode()).hexdigest() in document
        assert module.PROMPT in document


def test_rdf_different_kinds_do_not_link():
    items = [
        evidence.Evidence(source_id="s1", step="preprocess.text", text="Mercury"),
        evidence.Evidence(source_id="s1", step="discourse_analysis.analysis", text="MERCURY"),
    ]
    graph = rdf.run(
        items,
        lambda p, t: json.dumps(
            [dict(label=t, quote=t, kind="place" if t == "Mercury" else "other")]
        ),
    )
    assert "candidateSameLabel" not in graph


def test_enable_and_source_selection(monkeypatch, tmp_path):
    items = [
        evidence.Evidence(source_id="s1", step="preprocess.text", text="Alice"),
        evidence.Evidence(source_id="s2", step="preprocess.text", text="Bob"),
    ]
    monkeypatch.setattr(__main__, "read_core", lambda *args: items)
    monkeypatch.setattr(__main__, "text_model", lambda *args: object())
    monkeypatch.setenv("PHASE3_BASE_URL", "http://localhost:8000/v1")
    monkeypatch.setattr(
        "sys.argv",
        [
            "phase3",
            "--phase1-db",
            "p1",
            "--phase2-db",
            "p2",
            "--project",
            "test",
            "--model",
            "fake",
            "--output",
            str(tmp_path),
            "--enable",
            "dna",
            "--source",
            "s1",
        ],
    )

    def run(selected, analyze):
        assert [item.source_id for item in selected] == ["s1"]
        return {"statements": [], "actor_edges": []}

    monkeypatch.setattr(dna, "run", run)
    assert __main__.main() == 0
    manifest = json.loads((tmp_path / "run.json").read_text())
    assert manifest["sources"] == ["s1"]
    assert manifest["methods"]["dna"]["status"] == "done"
