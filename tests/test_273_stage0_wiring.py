"""#273: the switches, the two dispatch guards, the local review UI and the comparison harness.

Synthetic records and a fake MongoDB collection; no model, no network, no database.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from laclaugpt_data_analysis.stage0 import guards
from laclaugpt_data_analysis.stage0.contract import Stage0Config
from laclaugpt_data_analysis.stage0.switches import SwitchState

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def _record(routing: str = "approved", *, published: str | None = None) -> dict:
    return {
        "source_id": "s1",
        "stage_0": {"routing": routing, "policy_version": "stage0-v1"},
        "published_at": published or (NOW - timedelta(hours=2)).isoformat(),
        "approved": True,
    }


# ---------------------------------------------------------------- switches


def test_every_switch_defaults_to_off():
    state = SwitchState.from_env({})
    assert state.enabled is False
    assert state.model == ""
    assert state.filtering is False
    assert state.dispatch is False


def test_the_test_configuration_is_on_on_off_off():
    state = SwitchState.from_env(
        {
            "LACLAUGPT_STAGE0_ENABLED": "1",
            "LACLAUGPT_STAGE0_MODEL": "gemma4:e2b",
            "LACLAUGPT_STAGE0_FILTERING": "0",
            "LACLAUGPT_STAGE0_DISPATCH": "0",
        }
    )
    assert state.enabled and state.model == "gemma4:e2b"
    assert state.filtering is False and state.dispatch is False
    assert state.shadow is True


def test_filtering_off_downgrades_a_strict_mode_to_enrich_only():
    state = SwitchState(enabled=True, filtering=False)
    config = Stage0Config(mode="topic_and_entity")
    assert state.apply(config).mode == "enrich_only"


def test_filtering_on_leaves_the_configured_mode_alone():
    state = SwitchState(enabled=True, filtering=True)
    config = Stage0Config(mode="topic_and_entity")
    assert state.apply(config).mode == "topic_and_entity"


def test_switches_only_ever_reduce_what_stage0_does():
    """A switch must never turn enrich_only into a stricter gate."""
    for filtering in (True, False):
        state = SwitchState(enabled=True, filtering=filtering)
        assert state.apply(Stage0Config(mode="enrich_only")).mode == "enrich_only"


def test_model_switch_accepts_off_and_names():
    assert SwitchState.from_env({"LACLAUGPT_STAGE0_MODEL": "off"}).model == ""
    assert SwitchState.from_env({"LACLAUGPT_STAGE0_MODEL": "gemma4:e2b"}).model == "gemma4:e2b"


# ---------------------------------------------------------------- guards


def test_dispatch_enforcement_is_off_by_default():
    record = _record("hold")
    assert guards.guard_enqueue(record, state=SwitchState(), now=NOW).allowed is True
    assert guards.guard_worker_start(record, state=SwitchState(), now=NOW).allowed is True


def test_a_held_record_cannot_be_enqueued_or_started_when_enforcement_is_on():
    state = SwitchState(enabled=True, dispatch=True)
    held = {**_record("hold"), "approved": False}
    for guard in (guards.guard_enqueue, guards.guard_worker_start):
        verdict = guard(held, state=state, now=NOW)
        assert verdict.allowed is False
        assert "stage0_hold" in verdict.reason_codes


def test_a_rejected_record_is_refused_at_both_points():
    state = SwitchState(enabled=True, dispatch=True)
    for guard in (guards.guard_enqueue, guards.guard_worker_start):
        assert not guard(_record("rejected"), state=state, now=NOW)


def test_an_approved_fresh_record_passes_both_guards():
    state = SwitchState(enabled=True, dispatch=True)
    record = _record("approved")
    assert guards.guard_enqueue(record, state=state, now=NOW).allowed
    assert guards.guard_worker_start(record, state=state, now=NOW).allowed


def test_a_stale_record_is_refused_even_when_approved():
    state = SwitchState(enabled=True, dispatch=True)
    old = (NOW - timedelta(hours=200)).isoformat()
    verdict = guards.guard_worker_start(_record("approved", published=old), state=state, now=NOW)
    assert not verdict and "stale_beyond_window" in verdict.reason_codes


def test_the_publication_time_is_read_from_the_collector_fields():
    state = SwitchState(enabled=True, dispatch=True)
    record = {
        "stage_0": {"routing": "approved"},
        "approved": True,
        "provenance": {"captured_at": (NOW - timedelta(minutes=5)).isoformat()},
    }
    assert guards.guard_enqueue(record, state=state, now=NOW).allowed


def test_the_two_guards_are_separate_entry_points():
    source = Path(guards.__file__).read_text(encoding="utf-8")
    assert source.count("def guard_enqueue") == 1
    assert source.count("def guard_worker_start") == 1
    assert guards.guard_enqueue is not guards.guard_worker_start


# ---------------------------------------------------------------- tools


def _load_tool(name: str):
    path = Path(__file__).resolve().parents[1] / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


def test_comparison_reports_recall_and_per_language():
    tool = _load_tool("stage0_compare")
    items = [
        tool.LabelledItem("1", "artificial intelligence policy", "relevant", "en"),
        tool.LabelledItem("2", "hallitus ja tekoäly", "relevant", "fi"),
        tool.LabelledItem("3", "weather in helsinki", "irrelevant", "en"),
    ]
    baseline = tool.keyword_baseline(["artificial intelligence", "tekoäly"])

    def adapter(text: str) -> float:
        return 0.9 if ("ai" in text or "tekoäly" in text) else 0.0

    report = tool.compare(items, baseline=baseline, adapter=tool.adapter_at(adapter, 0.5))
    assert report["baseline"]["recall"] == 1.0
    assert report["adapter_recall_by_language"]["en"] == 0.0
    assert report["adapter_recall_by_language"]["fi"] == 1.0
    assert report["recall_gain"] == -0.5, "the adapter misses the English post the baseline finds"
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


def test_comparison_refuses_an_invented_label(tmp_path: Path):
    tool = _load_tool("stage0_compare")
    path = tmp_path / "split.jsonl"
    path.write_text('{"source_id": "1", "text": "x", "label": "maybe"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="label must be"):
        tool.load_split(path)


def test_review_ui_refuses_to_bind_off_loopback(monkeypatch):
    ui = _load_tool("stage0_review_ui")
    monkeypatch.setenv("LACLAUGPT_MONGODB_URI", "mongodb://localhost:27017")
    assert ui.main(["--host", "0.0.0.0", "--port", "0"]) == 2


def test_review_ui_appends_history_and_never_deletes():
    ui = _load_tool("stage0_review_ui")

    class FakeCollection:
        def __init__(self):
            self.calls = []

        def update_one(self, query, update):
            self.calls.append((query, update))

            class R:
                matched_count = 1
                modified_count = 1

            return R()

    collection = FakeCollection()
    ui.record_review(
        collection, source_url="https://example.invalid/1", decision="approved", note="on topic"
    )
    query, update = collection.calls[0]
    assert query["source_url"] == "https://example.invalid/1"
    assert update["$set"]["review.status"] == "ACCEPTED"
    assert update["$push"]["review.history"]["decision"] == "approved"
    with pytest.raises(ValueError):
        ui.record_review(collection, source_url="x", decision="maybe")


def test_review_ui_renders_reasons_so_a_reviewer_can_judge():
    ui = _load_tool("stage0_review_ui")
    page = ui.render(
        [
            {
                "source_url": "https://example.invalid/2",
                "content": {"text": "some held text"},
                "stage_0": {
                    "language": "fi",
                    "language_confidence": 0.7,
                    "routing": "hold",
                    "reason_codes": ["language_unknown"],
                },
            },
        ]
    )
    assert "some held text" in page and "language_unknown" in page and "Approve" in page
