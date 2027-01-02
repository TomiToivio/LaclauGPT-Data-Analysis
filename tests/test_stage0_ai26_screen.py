from laclaugpt_data_analysis.stage0 import ai26_screen
from laclaugpt_data_analysis.stage0.contract import LanguageRecord, Stage0Config, TopicRecord
from laclaugpt_data_analysis.stage0.runner import run_stage0


def test_language_filter_precedes_ner(monkeypatch):
    monkeypatch.setattr(
        ai26_screen, "identify", lambda _: LanguageRecord(code="sw", confidence=0.99)
    )

    def unexpected(*args):
        raise AssertionError("NER should not run")

    monkeypatch.setattr(ai26_screen, "extract_entities", unexpected)
    result = run_stage0(
        [{"source_id": "x", "video_description": "synthetic text"}],
        config=Stage0Config(profile="ai26_local"),
    )[0]
    assert result.routing == "rejected"
    assert result.reason_codes == ["language_not_allowed"]


def test_signifier_gate(monkeypatch):
    monkeypatch.setattr(
        ai26_screen, "identify", lambda _: LanguageRecord(code="fi", confidence=0.99)
    )
    monkeypatch.setattr(ai26_screen, "extract_entities", lambda *args: [])
    monkeypatch.setattr(ai26_screen, "load_signifiers", lambda _: ([], "hash"))
    config = Stage0Config(profile="ai26_local")
    raw = {"source_id": "x", "video_description": "Tekoälyn turvallisuus"}
    monkeypatch.setattr(ai26_screen, "screen", lambda *args: ([], {}))
    assert ai26_screen.run_ai26(raw, config).routing == "rejected"
    topic = TopicRecord(topic_id="AI", label="AI", score=1, matched=["Tekoälyn"])
    monkeypatch.setattr(ai26_screen, "screen", lambda *args: ([topic], {}))
    assert ai26_screen.run_ai26(raw, config).routing == "approved"


def test_failure_holds(monkeypatch):
    def offline(_):
        raise RuntimeError("offline")

    monkeypatch.setattr(ai26_screen, "identify", offline)
    result = ai26_screen.run_ai26({"text": "test"}, Stage0Config(profile="ai26_local"))
    assert result.status == "error"
    assert result.routing == "hold"
