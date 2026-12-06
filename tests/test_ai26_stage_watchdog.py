"""Synthetic tests for the AI26 stage watchdog (issue #152).

No network, no real health files: every case builds a temporary status file for
the collection and analysis stages, so the alarm logic is proven without
touching production.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from laclaugpt_data_analysis import ai26_stage_watchdog as watchdog
from laclaugpt_data_analysis.ai26_stage_watchdog import (
    Finding,
    assess_analysis,
    assess_collection,
    collect_findings,
    format_message,
    main,
)

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def _collection(*, failures: int = 0, last_success_hours: float = 0.0) -> dict[str, object]:
    success = NOW - timedelta(hours=last_success_hours)
    return {
        "consecutive_failures": failures,
        "last_status": 0 if failures == 0 else 2,
        "last_finished_at": success.isoformat(),
        "last_success_at": success.isoformat(),
        "threshold": 2,
        "version": 1,
    }


def _analysis(*, stall: int = 0, last_success_hours: float = 0.0) -> dict[str, object]:
    success = NOW - timedelta(hours=last_success_hours)
    return {
        "outcome": "cycle_completed" if stall == 0 else "preflight_rejected",
        "skip_streak": 0,
        "reject_streak": stall,
        "stall_streak": stall,
        "stall_reasons": {"preflight_rejected": stall} if stall else {},
        "last_success_utc": success.isoformat(),
        "escalation": "stalled" if stall else None,
        "timestamp_utc": NOW.isoformat(),
    }


def test_healthy_stages_produce_no_findings():
    assert assess_collection(_collection(), now=NOW) == []
    assert assess_analysis(_analysis(), now=NOW) == []


def test_missing_files_are_an_alert_not_silence():
    assert [f.reason for f in assess_collection(None, now=NOW)] == ["missing"]
    assert [f.reason for f in assess_analysis(None, now=NOW)] == ["missing"]


def test_consecutive_collection_failures_alert():
    findings = assess_collection(_collection(failures=2), now=NOW)
    assert [f.reason for f in findings] == ["consecutive_failures"]
    assert "consecutive_failures=2" in findings[0].detail


def test_one_failure_is_below_threshold():
    assert assess_collection(_collection(failures=1), now=NOW) == []


def test_stale_success_alerts_even_without_failure_counter():
    """The #152 shape: the stage is silently not running, not erroring."""
    findings = assess_collection(_collection(last_success_hours=20), now=NOW)
    assert [f.reason for f in findings] == ["stale"]


def test_analysis_stall_streak_alerts_with_reason_mix():
    findings = assess_analysis(_analysis(stall=16), now=NOW)
    assert [f.reason for f in findings] == ["stalled"]
    assert "stall_streak=16" in findings[0].detail
    assert "preflight_rejectedx16" in findings[0].detail


def test_analysis_stale_after_the_valid_long_cycle_window():
    # A healthy cycle can run 110 min; 3 h of silence is not a valid long cycle.
    assert assess_analysis(_analysis(last_success_hours=2), now=NOW) == []
    assert [f.reason for f in assess_analysis(_analysis(last_success_hours=4), now=NOW)] == [
        "stale"
    ]


def test_never_succeeded_is_distinct_from_stale():
    payload = _collection()
    payload.pop("last_success_at")
    assert [f.reason for f in assess_collection(payload, now=NOW)] == ["never_succeeded"]


def test_collect_findings_reads_both_sources(tmp_path: Path):
    collection = tmp_path / "collection.json"
    analysis = tmp_path / "analysis.json"
    collection.write_text(json.dumps(_collection(failures=3)), encoding="utf-8")
    analysis.write_text(json.dumps(_analysis(stall=2)), encoding="utf-8")

    findings = collect_findings(collection, analysis, now=NOW)
    assert {f.stage for f in findings} == {"collection", "analysis"}


def test_message_names_stage_reason_and_detail():
    message = format_message(
        [Finding("analysis", "stalled", "stall_streak=8 reasons=preflight_rejectedx8")], now=NOW
    )
    assert "AI26 production ALERT" in message
    assert "analysis: stalled" in message
    assert "stall_streak=8" in message


def test_dedup_alerts_once_then_recovers(tmp_path: Path, capsys, monkeypatch):
    """The same condition pages once; clearing it sends one recovery message."""
    # main() reads the wall clock, while the fixtures are anchored to NOW.
    # Freeze the clock, or this case silently starts failing three hours after
    # 2026-12-06T12:00Z when staleness becomes a second finding.
    monkeypatch.setattr(watchdog, "_now", lambda: NOW)
    collection = tmp_path / "collection.json"
    analysis = tmp_path / "analysis.json"
    state = tmp_path / "state.json"
    collection.write_text(json.dumps(_collection(failures=2)), encoding="utf-8")
    analysis.write_text(json.dumps(_analysis()), encoding="utf-8")

    args = [
        "--collection-health",
        str(collection),
        "--analysis-alert",
        str(analysis),
        "--state",
        str(state),
        "--dry-run",
    ]
    assert main(args) == 2
    first = capsys.readouterr().out
    assert "collection: consecutive_failures" in first

    # Same condition again: no second page (deduplicated by the saved state).
    state.write_text(json.dumps({"version": 1, "active": ["collection:consecutive_failures"]}))
    assert main(args) == 2
    assert "ALERT" not in capsys.readouterr().out

    # Recovery: the stage is healthy again.
    collection.write_text(json.dumps(_collection()), encoding="utf-8")
    assert main(args) == 0
    assert "RECOVERED" in capsys.readouterr().out


def test_missing_credentials_fail_loudly_rather_than_silently(tmp_path: Path, monkeypatch, capsys):
    collection = tmp_path / "collection.json"
    analysis = tmp_path / "analysis.json"
    collection.write_text(json.dumps(_collection(failures=2)), encoding="utf-8")
    analysis.write_text(json.dumps(_analysis()), encoding="utf-8")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("AI26_WATCHDOG_TELEGRAM_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_HOME_CHANNEL", raising=False)
    monkeypatch.delenv("AI26_WATCHDOG_TELEGRAM_CHAT", raising=False)

    code = main(
        [
            "--collection-health",
            str(collection),
            "--analysis-alert",
            str(analysis),
            "--state",
            str(tmp_path / "state.json"),
        ]
    )
    assert code == 1
    assert "no Telegram token/chat configured" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["2026-12-06T10:00:00Z", "2026-12-06T10:00:00+00:00"])
def test_utc_timestamps_parse_in_both_spellings(value: str):
    payload = _collection()
    payload["last_success_at"] = value
    assert assess_collection(payload, now=NOW) == []
