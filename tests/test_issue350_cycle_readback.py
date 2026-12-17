"""The cycle-vs-store reconciliation must not be fooled by the two clocks (#350).

The 17 December run could not reproduce a matched readback: the analysis log stamps Europe/Helsinki time and
the store's ``created_at`` is UTC. Comparing them directly puts the query window two hours away from the data
and produces a mismatch that reads like lost work.

These tests pin the three things that go wrong, in the order they actually went wrong for me:

1. the offset is applied (a naive parse leaves the window 2 h late);
2. the comparison returns what the store returns, not what a rounded interval hopes for;
3. a timestamp compared as a *string* to a BSON date matches nothing — the classic zero-result trap.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tools.ai26_cycle_readback import HELSINKI_WINTER, parse_cycles, reconcile, render

# Real timing: a run starts at :05 and reports its cycle ~65 minutes later, before the next start. A cycle
# that arrives after the next start is an overrunning run, and it is deliberately not attributed to either.
LOG = """[2026-12-17T12:05:00+02:00] AI26 Laskin analysis start run=ai26-distributed-001 max_tasks=10
2026-12-17 13:10:27,053 INFO    laclaugpt_data_analysis.distributed_worker: AI26 worker cycle: {'completed': 6, 'duplicate': 10, 'retry': 4, 'dead-letter': 0, 'claims': 20} failure_classes={'ValidationError': 4}
[2026-12-17T14:05:00+02:00] AI26 Laskin analysis start run=ai26-distributed-001 max_tasks=10
2026-12-17 15:12:08,120 INFO    laclaugpt_data_analysis.distributed_worker: AI26 worker cycle: {'completed': 2, 'duplicate': 5, 'retry': 8, 'claims': 15} failure_classes={}
"""


def test_the_log_window_is_converted_from_local_to_utc():
    cycles = parse_cycles(LOG)
    assert len(cycles) == 2
    assert cycles[0]["start_utc"] == datetime(2026, 12, 17, 10, 5, tzinfo=timezone.utc)
    assert cycles[0]["end_utc"] == datetime(2026, 12, 17, 11, 10, 27, tzinfo=timezone.utc)
    assert cycles[0]["completed"] == 6
    assert cycles[1]["end_utc"] == datetime(2026, 12, 17, 13, 12, 8, tzinfo=timezone.utc)


def test_without_the_offset_the_window_is_two_hours_late():
    naive = parse_cycles(LOG, local_offset=timedelta(0))
    aware = parse_cycles(LOG, local_offset=HELSINKI_WINTER)
    assert naive[0]["end_utc"] - aware[0]["end_utc"] == timedelta(hours=2)
    assert naive[0]["end_utc"].hour == 13 and aware[0]["end_utc"].hour == 11


def test_a_matching_store_reconciles_to_zero_delta():
    cycles = parse_cycles(LOG)
    seen: list[tuple[datetime, datetime]] = []

    def counter(start: datetime, end: datetime) -> int:
        seen.append((start, end))
        return 6 if len(seen) == 1 else 2

    rows = reconcile(cycles, counter)
    assert [row["match"] for row in rows] == [True, True]
    assert [row["delta"] for row in rows] == [0, 0]
    assert "no" not in render(rows).lower().replace("log_completed", "")


def test_a_genuine_mismatch_is_reported_per_cycle_not_averaged():
    cycles = parse_cycles(LOG)
    rows = reconcile(cycles, lambda start, end: 3 if start.hour == 10 else 2)
    assert rows[0]["match"] is False and rows[0]["delta"] == -3
    assert rows[1]["match"] is True
    assert "NO" in render(rows)


def test_a_string_cutoff_against_a_bson_date_matches_nothing():
    """The trap: the field is a date, so an ISO *string* comparison silently returns zero."""
    rows = [
        {"created_at": datetime(2026, 12, 17, 12, 9, tzinfo=timezone.utc)},
        {"created_at": datetime(2026, 12, 17, 12, 10, tzinfo=timezone.utc)},
        {"created_at": datetime(2026, 12, 17, 12, 11, tzinfo=timezone.utc)},
    ]
    start = datetime(2026, 12, 17, 10, 5, tzinfo=timezone.utc)
    end = datetime(2026, 12, 17, 12, 10, 27, tzinfo=timezone.utc)

    as_datetimes = sum(1 for row in rows if start <= row["created_at"] <= end)
    as_strings = sum(
        1
        for row in rows
        if "2026-12-17T10:05:00" <= str(row["created_at"]) <= "2026-12-17T12:10:27"
    )

    assert as_datetimes == 2
    assert as_strings == 0, "a string comparison must be shown to fail, not quietly used"
