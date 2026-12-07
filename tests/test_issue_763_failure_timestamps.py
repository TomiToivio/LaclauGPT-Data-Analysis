"""Repairing epoch-unit damage in the failure collection (issue #763, item 3).

Offline: the repair logic is exercised directly and the collection is a dict-backed double, so nothing
here can touch production data.

The invariants that matter: a **valid** timestamp is never rewritten, a **damaged** one is never silently
dropped, and the numeric shape actually found in the live collection (1,676 of 1,939 documents store
`created_at` as a float) is treated as damage rather than skipped.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "repair_failure_timestamps.py"
BOUND = datetime(2000, 1, 1, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)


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


# --- the shape actually found in production -------------------------------------------------


def test_a_float_second_count_is_converted_to_a_date(tool):
    """The live collection stores `created_at` as 1789976466.98, which reads as 1970-01-21 in ms."""
    repaired, kind = tool.normalise_created_at(1789976466.987541, now=NOW)
    assert repaired is not None
    assert repaired.year == 2026
    assert kind == "numeric-seconds"


def test_a_float_millisecond_count_is_converted_to_a_date(tool):
    repaired, kind = tool.normalise_created_at(1789976466987.5, now=NOW)
    assert repaired is not None and repaired.year == 2026
    assert kind == "numeric-millis"


def test_an_out_of_band_number_is_reported_not_rewritten(tool):
    for value in (0, 12, 1e20, -5):
        repaired, kind = tool.normalise_created_at(value, now=NOW)
        assert repaired is None
        assert kind in ("numeric-out-of-band", "numeric-implausible")


# --- the legacy datetime shape ---------------------------------------------------------------


def test_a_1970_datetime_rebuilds_into_a_plausible_date(tool):
    damaged = datetime(1970, 1, 21, 12, 0, tzinfo=timezone.utc)
    repaired, kind = tool.normalise_created_at(damaged, now=NOW)
    assert repaired is not None and repaired.year == 2026
    assert kind == "datetime-from-millis-misread"


def test_a_valid_datetime_is_never_touched(tool):
    healthy = datetime(2026, 12, 6, 15, 46, tzinfo=timezone.utc)
    repaired, kind = tool.normalise_created_at(healthy, now=NOW)
    assert repaired is None
    assert kind == "already-valid"


def test_a_datetime_that_does_not_rebuild_plausibly_is_reported(tool):
    absurd = datetime(1970, 1, 5, tzinfo=timezone.utc)  # four days after epoch
    repaired, kind = tool.normalise_created_at(absurd, now=NOW)
    assert repaired is None
    assert kind == "datetime-implausible"


def test_non_timestamp_values_are_left_alone(tool):
    for value in (None, True, False, "2026-12-06T15:46:00Z", {}):
        repaired, kind = tool.normalise_created_at(value, now=NOW)
        assert repaired is None
        assert kind == "not-a-timestamp"


def test_a_naive_datetime_is_interpreted_as_utc(tool):
    repaired, _ = tool.normalise_created_at(datetime(1970, 1, 21, 12, 0), now=NOW)
    assert repaired is not None and repaired.tzinfo is not None


def test_the_rebuild_is_exactly_the_inverse_of_the_bug(tool):
    """Round-trip: a real date stored as seconds-where-millis is recoverable to within a second."""
    real = datetime(2026, 12, 6, 15, 46, tzinfo=timezone.utc)
    damaged = datetime.fromtimestamp(real.timestamp() / 1000.0, timezone.utc)
    repaired, _ = tool.normalise_created_at(damaged, now=NOW)
    assert repaired is not None
    assert abs((repaired - real).total_seconds()) < 1


# --- the operator surface --------------------------------------------------------------------


def test_the_selector_covers_both_damage_shapes(tool):
    selector = tool.damaged_selector()
    assert "$or" in selector
    assert {"created_at": {"$type": ["double", "int", "long"]}} in selector["$or"]
    assert {"created_at": {"$lt": BOUND}} in selector["$or"]


class _Cursor(list):
    def limit(self, n):
        return _Cursor(self[:n])


class FakeCollection:
    def __init__(self):
        self.docs = [
            {"_id": 1, "created_at": 1789976466.987541},  # float seconds -> damaged
            {"_id": 2, "created_at": datetime(1970, 1, 21, 12, 0, tzinfo=timezone.utc)},
            {"_id": 3, "created_at": datetime(2026, 12, 6, tzinfo=timezone.utc)},  # healthy
        ]
        self.updates = []

    def estimated_document_count(self):
        return len(self.docs)

    def _matches(self, doc):
        value = doc["created_at"]
        if isinstance(value, datetime):
            return value < BOUND
        return isinstance(value, int | float)

    def count_documents(self, query):
        return sum(1 for d in self.docs if self._matches(d))

    def find(self, query):
        return _Cursor([d for d in self.docs if self._matches(d)])

    def update_one(self, query, update):
        self.updates.append((query, update))


def test_dry_run_writes_nothing_and_apply_writes_only_the_damaged(tool, monkeypatch):
    collection = FakeCollection()

    class Db(dict):
        def __getitem__(self, name):
            return collection

    class Client:
        def __init__(self, *a, **kw):
            pass

        def __getitem__(self, name):
            return Db()

    monkeypatch.setitem(sys.modules, "pymongo", type("m", (), {"MongoClient": Client}))
    monkeypatch.setenv("LACLAUGPT_MONGODB_URI", "mongodb://unused")
    monkeypatch.delenv("AI26_ENV", raising=False)

    assert tool.main(["--dry-run"]) == 0
    assert collection.updates == [], "a dry run must not write"

    assert tool.main(["--apply", "--env-file", ""]) == 0
    assert len(collection.updates) == 2, "both damaged shapes, and only those"
    assert {q["_id"] for q, _ in collection.updates} == {1, 2}
    for _, update in collection.updates:
        assert update["$set"]["created_at"] > BOUND
        assert "created_at_repaired_from" in update["$set"]
        assert "763" in update["$set"]["created_at_repaired_by"]
