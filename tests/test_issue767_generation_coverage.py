"""#767: "analysed" and "analysed by the current generation" are different numbers.

The #429 audit answers "has this document been analysed at all". After a prompt or generation-settings
change it answers yes for documents whose only result was produced by settings the running code no longer
uses, so a share computed from it mixes method generations in unknown proportion. These tests pin the
second number, and pin that the first one did not move.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ai26_ready_frame_audit as audit_tool  # noqa: E402

OLD = "878b4696225bf59a"
CURRENT = "3d245db914a28821"


def record(
    url: str, platform: str = "rss", priority: int = 1, published: str = "2026-11-01T10:00:00Z"
):
    return {
        "source_url": url,
        "source": {"platform": platform},
        "handoff": {"source_priority": priority, "published_at": published},
    }


def frame():
    return [
        record("https://rss.example/a", published="2026-11-03T10:00:00Z"),
        record("https://rss.example/b", published="2026-11-02T10:00:00Z"),
        record("https://rss.example/c", published="2026-11-01T10:00:00Z"),
    ]


def result(url: str, fingerprint: str, created_at) -> dict:
    return {"source_url": url, "generation_fingerprint": fingerprint, "created_at": created_at}


def test_a_stale_only_document_counts_as_analysed_but_not_as_current():
    rows = frame()
    analysed = {"https://rss.example/a", "https://rss.example/b"}
    current = {"https://rss.example/a"}

    report = audit_tool.audit(rows, analysed, current)

    row = report["platforms"]["rss"]
    assert row["analysed"] == 2
    assert row["current"] == 1
    assert row["stale_only"] == 1
    assert row["current_share"] == round(1 / 3, 4)
    assert report["current"] == 1
    assert report["stale_only"] == 1
    assert report["current_share"] == round(1 / 3, 4)


def test_without_current_urls_the_429_report_is_unchanged():
    report = audit_tool.audit(frame(), {"https://rss.example/a"})

    assert "current" not in report
    assert "current_share" not in report
    row = report["platforms"]["rss"]
    assert row["analysed"] == 1
    assert "current" not in row
    assert "stale_only" not in row


def test_an_empty_frame_measures_zero_current_coverage_not_a_division_error():
    report = audit_tool.audit([], [], set())

    assert report["current"] == 0
    assert report["current_share"] == 0.0
    assert report["stale_only"] == 0


def test_newest_fingerprint_reads_an_epoch_float_and_a_bson_date_together():
    rows = [
        # #504: the legacy producer wrote epoch seconds, the current one a BSON date.
        result("https://rss.example/a", OLD, 1795357414.895955),
        result(
            "https://rss.example/b", CURRENT, datetime(2026, 12, 7, 18, 7, 42, tzinfo=timezone.utc)
        ),
    ]

    assert audit_tool.newest_fingerprint(rows) == CURRENT


def test_newest_fingerprint_without_a_readable_timestamp_is_empty():
    assert audit_tool.newest_fingerprint([]) == ""
    assert audit_tool.newest_fingerprint([result("https://rss.example/a", CURRENT, None)]) == ""


def test_render_shows_the_generation_columns_only_when_coverage_was_measured():
    rows = frame()
    measured = audit_tool.render(
        audit_tool.audit(rows, {"https://rss.example/a"}, {"https://rss.example/a"})
    )
    plain = audit_tool.render(audit_tool.audit(rows, {"https://rss.example/a"}))

    assert "current share" in measured
    assert "stale-only" in measured
    assert "current share" not in plain
    assert "stale-only" not in plain


def test_the_rendered_report_never_prints_a_source_url():
    rows = frame()
    text = audit_tool.render(
        audit_tool.audit(rows, {"https://rss.example/a"}, {"https://rss.example/a"})
    )

    assert "http" not in text


def test_the_current_generation_gate_is_opt_in():
    rows = frame()
    report = audit_tool.audit(rows, {"https://rss.example/a"}, set())

    assert audit_tool.verdict(report, fail_under=0.0) == []
    problems = audit_tool.verdict(report, fail_under=0.0, fail_under_current=0.5)
    assert len(problems) == 1
    assert "current generation" in problems[0]
