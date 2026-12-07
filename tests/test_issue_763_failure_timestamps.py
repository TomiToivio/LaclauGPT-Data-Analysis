"""Repairing epoch-unit damage in the failure collection (issue #763, item 3).

Offline: the repair logic is exercised directly, and the collection is a dict-backed double, so nothing
here can touch production data.

The invariant that matters: a **correct** timestamp must never be rewritten, and a **damaged** one must
not be silently dropped either — it is reported.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "repair_failure_timestamps.py"


def _load():
    spec = importlib.util.spec_from_file_location("repair_failure_timestamps", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    return _load()


def test_a_1970_timestamp_rebuilds_into_a_plausible_date(tool):
    """1.79e9 read as milliseconds lands in January 1970; read as seconds it is a 2026 date."""
    damaged = datetime(1970, 1, 21, 12, 0, tzinfo=timezone.utc)
    rebuilt = tool.rebuild_timestamp(damaged, now=datetime(2026, 12, 7, tzinfo=timezone.utc))
    assert rebuilt is not None
    assert rebuilt.year == 2026
    assert rebuilt > tool.PLAUSIBLE_AFTER


def test_a_current_timestamp_is_never_touched(tool):
    healthy = datetime(2026, 12, 6, 15, 46, tzinfo=timezone.utc)
    assert tool.rebuild_timestamp(healthy) is None


def test_a_value_that_does_not_rebuild_plausibly_is_reported_not_rewritten(tool):
    """Far-future damage must not be 'repaired' into another wrong date."""
    absurd = datetime(1970, 1, 5, tzinfo=timezone.utc)  # four days after epoch
    assert tool.rebuild_timestamp(absurd) is None


def test_non_datetime_values_are_left_alone(tool):
    for value in (None, 0, 1779000000, "2026-12-06T15:46:00Z", {}):
        assert tool.rebuild_timestamp(value) is None


def test_a_naive_datetime_is_interpreted_as_utc(tool):
    naive = datetime(1970, 1, 21, 12, 0)
    rebuilt = tool.rebuild_timestamp(naive, now=datetime(2026, 12, 7, tzinfo=timezone.utc))
    assert rebuilt is not None and rebuilt.year == 2026


def test_the_rebuild_is_exactly_the_inverse_of_the_bug(tool):
    """Round-trip: a real date stored as seconds-where-millis is recoverable to within a second."""
    real = datetime(2026, 12, 6, 15, 46, tzinfo=timezone.utc)
    damaged = datetime.fromtimestamp(real.timestamp() / 1000.0, timezone.utc)
    rebuilt = tool.rebuild_timestamp(damaged, now=datetime(2026, 12, 7, tzinfo=timezone.utc))
    assert rebuilt is not None
    assert abs((rebuilt - real).total_seconds()) < 1


class FakeCollection:
    def __init__(self):
        self.docs = [
            {"_id": 1, "created_at": datetime(1970, 1, 21, 12, 0, tzinfo=timezone.utc)},
            {"_id": 2, "created_at": datetime(2026, 12, 6, tzinfo=timezone.utc)},
        ]
        self.updates = []

    def count_documents(self, query):
        return sum(1 for d in self.docs if d["created_at"] < tool_bound)

    def find(self, query):
        return _Cursor([d for d in self.docs if d["created_at"] < tool_bound])

    def update_one(self, query, update):
        self.updates.append((query, update))


tool_bound = datetime(2000, 1, 1, tzinfo=timezone.utc)


class _Cursor(list):
    def limit(self, n):
        return _Cursor(self[:n])


def test_dry_run_writes_nothing_and_apply_writes_once(tool, monkeypatch, capsys):
    collection = FakeCollection()

    class Db(dict):
        def __getitem__(self, name):
            return collection

    class Client:
        def __init__(self, *a, **kw):
            pass

        def __getitem__(self, name):
            return Db()

    fake_pymongo = type("m", (), {"MongoClient": Client})
    monkeypatch.setitem(sys.modules, "pymongo", fake_pymongo)
    monkeypatch.setenv("LACLAUGPT_MONGODB_URI", "mongodb://unused")
    monkeypatch.delenv("AI26_ENV", raising=False)

    assert tool.main(["--dry-run"]) == 0
    assert collection.updates == [], "a dry run must not write"

    assert tool.main(["--apply", "--env-file", ""]) == 0
    assert len(collection.updates) == 1
    query, update = collection.updates[0]
    assert query == {"_id": 1}
    assert update["$set"]["created_at"] > tool_bound
    assert update["$set"]["created_at_repaired_from"] == datetime(
        1970, 1, 21, 12, 0, tzinfo=timezone.utc
    )
    assert "763" in update["$set"]["created_at_repaired_by"]
