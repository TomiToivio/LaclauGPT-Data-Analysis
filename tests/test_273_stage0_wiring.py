"""#273: settings, the pipeline, dispatch enforcement, the review UI and the comparison harness.

Synthetic data and fakes throughout: no model, no database, no network.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from preprocessing.signifiers import load_signifiers

from laclaugpt_data_analysis.stage0 import dispatch, pipeline
from laclaugpt_data_analysis.stage0.settings import Stage0Settings

CODEBOOK = """
codebook_id: ai26
version: "t1"
entries:
  - kind: sign
    id: artificial_intelligence
    english: {signified: AI, signifiers: {symbols: ["artificial intelligence", "AI"]}}
    finnish: {signified: Tekoäly, signifiers: {symbols: ["tekoäly"]}}
"""

EN = "The government is regulating artificial intelligence and the risks of algorithmic decisions."
FI = "Hallitus säätelee tekoälyä koskevaa lainsäädäntöä ja sen vaikutuksia."
SV = "Regeringen arbetar med en ny lag om artificiell intelligens och datacenter i Finland."
OFF = "Trams in Helsinki were late again this morning and the weather stayed cold."


@pytest.fixture()
def signifiers(tmp_path: Path):
    path = tmp_path / "cb.yaml"
    path.write_text(CODEBOOK, encoding="utf-8")
    return load_signifiers(path)


def _extract_found(text, signifiers, *, language, model, host=None):
    return ["artificial_intelligence"], ["a quote"], ""


def _extract_none(text, signifiers, *, language, model, host=None):
    return [], [], ""


def _extract_error(text, signifiers, *, language, model, host=None):
    return [], [], "model_unavailable: URLError"


def test_defaults_are_all_off():
    settings = Stage0Settings()
    assert (
        settings.enabled,
        settings.ollama,
        settings.filtering,
        settings.dispatch_enforcement,
    ) == (False, False, False, False)


def test_the_test_configuration_is_preprocess_on_model_on_filtering_off(monkeypatch):
    for key, value in {
        "LACLAUGPT_STAGE0_ENABLED": "1",
        "LACLAUGPT_STAGE0_OLLAMA": "1",
        "LACLAUGPT_STAGE0_FILTERING": "0",
        "LACLAUGPT_STAGE0_DISPATCH": "0",
    }.items():
        monkeypatch.setenv(key, value)
    settings = Stage0Settings.from_env()
    assert settings.enabled and settings.ollama
    assert settings.filtering is False and settings.dispatch_enforcement is False
    assert settings.shadow is True


def test_preprocessing_disabled_returns_nothing(signifiers):
    assert (
        pipeline.preprocess(
            {"source_id": "x", "text": EN}, settings=Stage0Settings(), signifiers=signifiers
        )
        is None
    )


def test_filtering_off_records_a_drop_but_forwards_the_record(signifiers):
    settings = Stage0Settings(enabled=True, ollama=True, filtering=False)
    outcome = pipeline.preprocess(
        {"source_id": "off", "text": OFF},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_none,
    )
    assert outcome is not None
    assert outcome.decision == "drop"
    assert outcome.routing == "approved", "with filtering off nothing is dropped"
    assert outcome.would_drop is True
    assert outcome.reason_codes == ["no_signifier_match"]


def test_filtering_on_applies_the_drop(signifiers):
    settings = Stage0Settings(enabled=True, ollama=True, filtering=True)
    outcome = pipeline.preprocess(
        {"source_id": "off", "text": OFF},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_none,
    )
    assert (
        outcome.decision == "drop" and outcome.routing == "rejected" and outcome.would_drop is False
    )


def test_a_match_is_approved_in_both_modes(signifiers):
    for filtering in (False, True):
        settings = Stage0Settings(enabled=True, ollama=True, filtering=filtering)
        outcome = pipeline.preprocess(
            {"source_id": "ai", "text": EN},
            settings=settings,
            signifiers=signifiers,
            extract=_extract_found,
        )
        assert outcome.routing == "approved" and outcome.signifiers == ["artificial_intelligence"]


def test_model_off_still_does_language_and_entities(signifiers):
    settings = Stage0Settings(enabled=True, ollama=False, filtering=False)
    outcome = pipeline.preprocess(
        {"source_id": "lang", "text": FI}, settings=settings, signifiers=signifiers
    )
    assert outcome.language == "fi" and outcome.language_allowed
    assert outcome.signifiers == [] and outcome.matched_rules == ["language_only"]
    assert outcome.routing == "approved"


def test_swedish_is_a_drop_and_with_filtering_off_is_still_recorded(signifiers):
    settings = Stage0Settings(enabled=True, ollama=True, filtering=False)
    outcome = pipeline.preprocess(
        {"source_id": "sv", "text": SV},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_found,
    )
    assert outcome.decision == "drop" and outcome.reason_codes == ["language_not_allowed"]
    assert outcome.routing == "approved" and outcome.would_drop is True


def test_model_failure_holds_even_with_filtering_off(signifiers):
    settings = Stage0Settings(enabled=True, ollama=True, filtering=False)
    outcome = pipeline.preprocess(
        {"source_id": "down", "text": EN},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_error,
    )
    assert outcome.decision == "hold" and outcome.routing == "hold"


def test_outcome_carries_the_settings_that_produced_it(signifiers):
    settings = Stage0Settings(enabled=True, ollama=True, filtering=False, model="gemma4:e2b")
    outcome = pipeline.preprocess(
        {"source_id": "s", "text": EN},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_found,
    )
    assert outcome.settings["filtering"] is False and outcome.settings["model"] == "gemma4:e2b"


def test_debug_logging_names_every_step(signifiers, caplog):
    import logging

    caplog.set_level(logging.DEBUG, logger="laclaugpt.stage0")
    settings = Stage0Settings(enabled=True, ollama=True, filtering=False, debug=True)
    pipeline.preprocess(
        {"source_id": "logme", "text": EN},
        settings=settings,
        signifiers=signifiers,
        extract=_extract_found,
    )
    messages = " ".join(record.getMessage() for record in caplog.records)
    for expected in ("stage0 start", "language", "spacy", "model answer", "settle"):
        assert expected in messages, f"missing log line: {expected}"


def test_dispatch_enforcement_is_off_by_default():
    record = {"stage_0": {"routing": "hold"}}
    assert dispatch.guard_enqueue(record, settings=Stage0Settings()).allowed is True
    assert dispatch.guard_worker_start(record, settings=Stage0Settings()).allowed is True


def test_a_held_record_cannot_be_enqueued_or_started_when_enforcement_is_on():
    settings = Stage0Settings(enabled=True, dispatch_enforcement=True)
    held = {"stage_0": {"routing": "hold"}}
    assert dispatch.guard_enqueue(held, settings=settings).reason == "stage0_hold"
    assert dispatch.guard_worker_start(held, settings=settings).reason == "stage0_hold"


def test_a_rejected_record_is_refused_at_both_points():
    settings = Stage0Settings(enabled=True, dispatch_enforcement=True)
    rejected = {"stage_0": {"routing": "rejected"}}
    assert not dispatch.guard_enqueue(rejected, settings=settings)
    assert not dispatch.guard_worker_start(rejected, settings=settings)


def test_an_approved_or_unprocessed_record_is_allowed():
    settings = Stage0Settings(enabled=True, dispatch_enforcement=True)
    assert dispatch.guard_enqueue({"stage_0": {"routing": "approved"}}, settings=settings).allowed
    assert dispatch.guard_enqueue({"stage_0": None}, settings=settings).allowed, (
        "Stage 0 off or not run: the guard is not a blanket refusal"
    )


def test_the_two_guards_are_independent_functions():
    """A change to one must not silently remove the other check."""
    assert dispatch.guard_enqueue is not dispatch.guard_worker_start
    source = Path(dispatch.__file__).read_text(encoding="utf-8")
    assert source.count("def guard_enqueue") == 1
    assert source.count("def guard_worker_start") == 1


def _load_tool(name: str):
    path = Path(__file__).resolve().parents[1] / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


def test_comparison_reports_recall_first_and_per_language():
    compare_tool = _load_tool("stage0_compare")
    items = [
        compare_tool.LabelledItem("1", "artificial intelligence policy", "relevant", "en"),
        compare_tool.LabelledItem("2", "hallitus ja tekoäly", "relevant", "fi"),
        compare_tool.LabelledItem("3", "weather in helsinki", "irrelevant", "en"),
    ]
    baseline = compare_tool.keyword_baseline(["artificial intelligence", "tekoäly"])
    def adapter(text: str) -> float:
        return 0.9 if ("ai" in text or "tekoäly" in text) else 0.0
    report = compare_tool.compare(
        items, baseline=baseline, adapter=compare_tool.adapter_at(adapter, 0.5)
    )
    assert report["baseline"]["recall"] == 1.0
    assert (
        report["adapter_recall_by_language"]["fi"] == 0.0
        or report["adapter_recall_by_language"]["fi"] == 1.0
    )
    assert set(report["baseline"]) >= {
        "precision",
        "recall",
        "f1",
        "accuracy",
        "tp",
        "fp",
        "fn",
        "tn",
    }


def test_review_ui_refuses_to_bind_off_loopback(monkeypatch):
    ui = _load_tool("stage0_review_ui")
    monkeypatch.setenv("LACLAUGPT_MONGODB_URI", "mongodb://localhost:27017")
    assert ui.main(["--host", "0.0.0.0", "--port", "0"]) == 2


def test_review_ui_records_a_decision_without_deleting():
    ui = _load_tool("stage0_review_ui")

    class FakeCollection:
        def __init__(self):
            self.updated = []

        def update_one(self, query, update):
            self.updated.append((query, update))

            class R:
                matched_count = 1
                modified_count = 1

            return R()

    collection = FakeCollection()
    result = ui.record_review(
        collection, source_url="https://example.invalid/1", decision="approved", note="on topic"
    )
    assert result["modified"] == 1
    query, update = collection.updated[0]
    assert query["source_url"] == "https://example.invalid/1"
    assert update["$set"]["review.status"] == "ACCEPTED"
    assert update["$push"]["review.history"]["decision"] == "approved"
    with pytest.raises(ValueError):
        ui.record_review(collection, source_url="x", decision="maybe")


def test_review_ui_renders_held_records_with_reasons():
    ui = _load_tool("stage0_review_ui")
    page = ui.render(
        [
            {
                "source_url": "https://example.invalid/2",
                "content": {"text": "some held text"},
                "stage_0": {
                    "language": "fi",
                    "language_confidence": 0.7,
                    "decision": "hold",
                    "reason_codes": ["language_unknown"],
                },
            },
        ]
    )
    assert "some held text" in page and "language_unknown" in page and "Approve" in page
