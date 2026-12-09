"""The Stage 0 preprocessing step (#841): language → entities → signifiers → drop/hold.

Synthetic records and a faked Ollama transport. No network, no model, no database.
"""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest
from preprocessing import load_signifiers, process_record, summarize
from preprocessing import step_0_preprocess as step

CODEBOOK = """
codebook_id: ai26
version: "test-1"
entries:
  - kind: sign
    id: artificial_intelligence
    english: {signified: AI, signifiers: {symbols: ["artificial intelligence", "AI"]}}
    finnish: {signified: Tekoäly, signifiers: {symbols: ["tekoäly", "tekoälyä"]}}
  - kind: sign
    id: data_centre
    english: {signified: Data centre, signifiers: {symbols: ["data centre"]}}
    finnish: {signified: Datakeskus, signifiers: {symbols: ["datakeskus"]}}
  - kind: formation
    id: ignored
    english: {label: x}
"""


@pytest.fixture()
def signifiers(tmp_path: Path):
    path = tmp_path / "codebook.yaml"
    path.write_text(CODEBOOK, encoding="utf-8")
    return load_signifiers(path)


def _reply(payload: dict) -> dict:
    return {"message": {"content": json.dumps(payload)}}


def test_signifiers_come_from_the_shared_codebook_not_a_private_list(signifiers):
    assert {item.entry_id for item in signifiers.items} == {
        "artificial_intelligence",
        "data_centre",
    }
    assert signifiers.languages == ("en", "fi")
    block = signifiers.prompt_block("fi")
    assert "tekoäly" in block and "datakeskus" in block
    assert "data centre" not in block  # language-specific block


def test_english_is_processed(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["artificial_intelligence"], "evidence": ["AI"], "reason": "mentions AI"}
        ),
    )
    result = process_record(
        {
            "source_id": "en1",
            "text": "The government is regulating artificial intelligence and its risks.",
        },
        signifiers,
    )
    assert result.language == "en" and result.language_allowed
    assert result.decision == "approved"
    assert result.signifiers == ["artificial_intelligence"]


def test_finnish_is_processed(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["data_centre"], "evidence": ["datakeskus"], "reason": "x"}
        ),
    )
    result = process_record(
        {"source_id": "fi1", "text": "Hallitus rakentaa uuden datakeskuksen Itä-Suomeen."},
        signifiers,
    )
    assert result.language == "fi"
    assert result.decision == "approved" and result.signifiers == ["data_centre"]


def test_swedish_and_other_languages_are_dropped_with_a_reason(signifiers, monkeypatch):
    called = {"n": 0}

    def _should_not_be_called(*args, **kwargs):
        called["n"] += 1
        return _reply({"signifiers": []})

    monkeypatch.setattr(step, "_post", _should_not_be_called)
    result = process_record(
        {
            "source_id": "sv1",
            "text": "Regeringen arbetar med en ny lag om artificiell intelligens och datacenter.",
        },
        signifiers,
    )
    assert result.language != "en" and result.language != "fi"
    assert result.decision == "drop"
    assert result.reason_codes == ["language_not_allowed"]
    assert called["n"] == 0, (
        "the model must not be asked about a post whose language is filtered out"
    )


def test_short_text_is_dropped_before_the_model(signifiers, monkeypatch):
    monkeypatch.setattr(
        step, "_post", lambda *a, **k: pytest.fail("model must not run on empty text")
    )
    result = process_record({"source_id": "empty", "text": "  "}, signifiers)
    assert result.decision == "drop" and result.reason_codes == ["insufficient_text"]


def test_video_description_is_used_when_the_text_is_empty(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["artificial_intelligence"], "evidence": [], "reason": "x"}
        ),
    )
    result = process_record(
        {
            "source_id": "vid",
            "description": "A short video about how artificial intelligence changes work in Finland.",
        },
        signifiers,
    )
    assert result.decision == "approved"


def test_no_signifier_means_drop_but_the_reason_is_recorded(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply({"signifiers": [], "evidence": [], "reason": "no match"}),
    )
    result = process_record(
        {"source_id": "off", "text": "Weather in Helsinki is cold and the trams are late again."},
        signifiers,
    )
    assert result.decision == "drop"
    assert result.reason_codes == ["no_signifier_match"]


def test_model_failure_holds_rather_than_dropping(signifiers, monkeypatch):
    def _down(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(step, "_post", _down)
    result = process_record(
        {
            "source_id": "down",
            "text": "A long enough English sentence about artificial intelligence policy.",
        },
        signifiers,
    )
    assert result.decision == "hold"
    assert result.reason_codes == ["model_unavailable"]


def test_invalid_json_holds(signifiers, monkeypatch):
    monkeypatch.setattr(step, "_post", lambda *a, **k: {"message": {"content": "not json at all"}})
    result = process_record(
        {
            "source_id": "bad",
            "text": "Another long enough English sentence about datacentres and AI.",
        },
        signifiers,
    )
    assert result.decision == "hold" and result.reason_codes == ["model_invalid_response"]


def test_an_invented_signifier_id_cannot_approve_a_post(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["quantum_blockchain"], "evidence": [], "reason": "x"}
        ),
    )
    result = process_record(
        {
            "source_id": "made-up",
            "text": "Another long enough English sentence about datacentres and AI.",
        },
        signifiers,
    )
    assert result.decision == "hold" and result.reason_codes == ["model_invalid_response"]


def test_spacy_absence_records_a_note_instead_of_failing(signifiers, monkeypatch):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["artificial_intelligence"], "evidence": [], "reason": "x"}
        ),
    )
    result = process_record(
        {
            "source_id": "ner",
            "text": "The prime minister discussed artificial intelligence with ministers in Helsinki today.",
        },
        signifiers,
    )
    assert result.entities == []
    assert "spacy" in result.tool_versions


def test_cli_writes_a_stage_0_block_and_a_summary(signifiers, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        step,
        "_post",
        lambda *a, **k: _reply(
            {"signifiers": ["artificial_intelligence"], "evidence": ["AI"], "reason": "x"}
        ),
    )
    records = tmp_path / "in.jsonl"
    records.write_text(
        json.dumps(
            {
                "source_id": "a",
                "text": "Regulation of artificial intelligence is moving forward in Finland now.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "out.jsonl"
    code = step.main(
        [
            "--input",
            str(records),
            "--out",
            str(out),
            "--signifiers",
            _write(signifiers, tmp_path),
            "--summary",
        ]
    )
    assert code == 0
    line = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert line["stage_0"]["decision"] == "approved"
    assert line["stage_0"]["signifiers"] == ["artificial_intelligence"]
    summary = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert summary["decisions"] == {"approved": 1}


def _write(signifiers, tmp_path: Path) -> str:
    path = tmp_path / "codebook_for_cli.yaml"
    path.write_text(CODEBOOK, encoding="utf-8")
    return str(path)


def test_summary_counts_decisions_and_reasons(signifiers, monkeypatch):
    replies = [
        {"signifiers": ["artificial_intelligence"], "evidence": [], "reason": ""},
        {"signifiers": [], "evidence": [], "reason": ""},
    ]
    seq = iter(replies)
    monkeypatch.setattr(step, "_post", lambda *a, **k: _reply(next(seq)))
    results = [
        process_record(
            {
                "source_id": "1",
                "text": "A long English sentence about artificial intelligence and its governance.",
            },
            signifiers,
        ),
        process_record(
            {
                "source_id": "2",
                "text": "A long English sentence about the weather in Helsinki this winter.",
            },
            signifiers,
        ),
    ]
    summary = summarize(results)
    assert summary["decisions"] == {"approved": 1, "drop": 1}
    assert summary["reasons"] == {"no_signifier_match": 1}
