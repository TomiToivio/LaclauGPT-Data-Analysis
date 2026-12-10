"""Regression tests for the #506 per-tick operational journal."""

from __future__ import annotations

import json

from laclaugpt_data_analysis.ai26_tick_telemetry import append_tick


def test_all_exit_classes_are_distinct_and_sanitized(tmp_path):
    path = tmp_path / "private" / "ai26-analysis-ticks.jsonl"
    cases = [
        ("preflight", 2, False, "preflight_rejected"),
        ("lock", 3, False, "already_running"),
        ("check", 0, True, "check_ok"),
        ("complete", 0, False, "cycle_completed"),
        ("complete", 4, False, "cycle_failed"),
        ("worker", 124, False, "cycle_failed"),
    ]
    for stage, status, check, expected in cases:
        event = append_tick(path, stage=stage, exit_code=status, check_only=check)
        assert event["outcome"] == expected
        assert event["timestamp_utc"].endswith("+00:00")
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(lines) == len(cases)
    assert [row["outcome"] for row in lines] == [case[3] for case in cases]
    assert "source_text" not in path.read_text()
    assert path.stat().st_mode & 0o077 == 0


def test_completed_tick_reports_explicit_worker_and_report_status(tmp_path):
    event = append_tick(
        tmp_path / "ticks.jsonl",
        stage="complete",
        exit_code=0,
        check_only=False,
        worker_status="0",
        report_status="0",
        git_sha="abc123",
    )
    assert event["worker_status"] == "0"
    assert event["report_status"] == "0"
    assert event["git_sha"] == "abc123"


def test_cycle_carries_started_finished_and_elapsed_seconds(tmp_path):
    # #862 item 3: emit the cycle's start and finish so p95 runtime is a query, not an inference.
    event = append_tick(
        tmp_path / "ticks.jsonl",
        stage="complete",
        exit_code=0,
        check_only=False,
        cycle_started="2026-12-10T10:00:00+00:00",
    )
    assert event["cycle_started_utc"] == "2026-12-10T10:00:00+00:00"
    assert event["cycle_finished_utc"] is not None
    assert event["cycle_elapsed_seconds"] >= 0
    # the finished stamp must be later than (or equal to) a start in the past
    from datetime import datetime

    started = datetime.fromisoformat(event["cycle_started_utc"])
    finished = datetime.fromisoformat(event["cycle_finished_utc"])
    assert finished >= started
    # a naive start is treated as UTC, not dropped
    naive = append_tick(
        tmp_path / "naive.jsonl",
        stage="complete",
        exit_code=0,
        check_only=False,
        cycle_started="2026-12-10T10:00:00",
    )
    assert naive["cycle_started_utc"].endswith("+00:00")


def test_skipped_tick_has_no_cycle_elapsed_fields(tmp_path):
    # a skip has no worker, so it must not fabricate an elapsed runtime
    event = append_tick(tmp_path / "skip.jsonl", stage="lock", exit_code=3, check_only=False)
    assert event["outcome"] == "already_running"
    assert "cycle_started_utc" not in event
    assert "cycle_elapsed_seconds" not in event


def test_malformed_cycle_start_never_fails_the_tick(tmp_path):
    # a bad stamp is recorded as malformed; the outcome must still land in the journal
    event = append_tick(
        tmp_path / "bad.jsonl",
        stage="complete",
        exit_code=0,
        check_only=False,
        cycle_started="not-a-timestamp",
    )
    assert event["outcome"] == "cycle_completed"
    assert event.get("cycle_started_malformed") is True
    assert event.get("cycle_elapsed_seconds") is None
