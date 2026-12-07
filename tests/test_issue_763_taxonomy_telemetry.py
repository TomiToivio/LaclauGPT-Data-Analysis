"""Per-run taxonomy coercion accounting (issue #763).

Offline: no Mongo, no network. The point of these tests is that a coerced value stops being invisible —
it is counted, bounded, attributed to a codebook revision, and written once per cycle.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from laclaugpt_data_analysis.ai26_taxonomy_telemetry import (
    MAX_GROUPS,
    drift_collection_name,
    summarise_and_write,
    summarise_substitutions,
    write_cycle_summary,
)


class FakeCollection:
    """Only the surface the telemetry uses."""

    def __init__(self, name: str = "ai26__analysis_failures") -> None:
        self.name = name
        self.docs: dict[tuple, dict[str, Any]] = {}
        self.database = {"ai26__analysis_taxonomy_drift": FakeCollection.__new__(FakeCollection)}

    def find_one(self, query, projection=None):
        return self.docs.get(tuple(sorted(query.items())))

    def update_one(self, query, update, *, upsert=False):
        key = tuple(sorted(query.items()))
        self.docs.setdefault(key, {}).update(update.get("$set", {}))
        return None

    def __getitem__(self, name):
        return getattr(self, "_drift", None) or self


def _subs(*pairs):
    return [{"model": m, "field": f, "value": v} for m, f, v in pairs]


def test_a_clean_cycle_writes_nothing() -> None:
    """A row of zeroes would later be mistaken for evidence of a problem."""
    assert (
        summarise_substitutions(
            [],
            project_id="ai26",
            run_id="r1",
            codebook_revision="cb1",
            cycle_id="c1",
        )
        is None
    )


def test_coercions_are_aggregated_by_field_and_value() -> None:
    summary = summarise_substitutions(
        _subs(
            ("CriticalAIObject", "types", "system"),
            ("CriticalAIObject", "types", "system"),
            ("CompositionObservation", "feature", "sequence"),
        ),
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert summary is not None
    assert summary["total_coerced"] == 3
    assert summary["distinct_values"] == 2
    assert summary["codebook_revision"] == "cb1"
    assert summary["cycle_id"] == "c1"
    top = summary["groups"][0]
    assert top == {"model": "CriticalAIObject", "field": "types", "value": "system", "count": 2}


def test_the_document_is_bounded_but_the_total_stays_exact() -> None:
    many = _subs(*[("M", "f", f"v{i}") for i in range(MAX_GROUPS + 25)])
    summary = summarise_substitutions(
        many, project_id="ai26", run_id="r1", codebook_revision="cb1", cycle_id="c1"
    )
    assert summary is not None
    assert len(summary["groups"]) == MAX_GROUPS
    assert summary["groups_truncated"] is True
    assert summary["distinct_values"] == MAX_GROUPS + 25
    assert summary["total_coerced"] == MAX_GROUPS + 25


def test_an_empty_field_is_not_counted() -> None:
    summary = summarise_substitutions(
        [{"model": "M", "field": "", "value": "x"}],
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert summary is None


def test_the_same_cycle_is_written_once() -> None:
    collection = FakeCollection()
    summary = summarise_substitutions(
        _subs(("M", "f", "v")),
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert summary is not None
    assert write_cycle_summary(collection, summary) == "inserted"
    assert write_cycle_summary(collection, summary) == "updated"
    assert len(collection.docs) == 1


def test_the_drift_collection_inherits_the_study_namespace() -> None:
    assert drift_collection_name("ai26__analysis_failures") == "ai26__analysis_taxonomy_drift"
    assert drift_collection_name("fi27__analysis_failures") == "fi27__analysis_taxonomy_drift"
    # An unexpected name must not silently produce a plausible-looking collection.
    assert drift_collection_name("failures") == "failures_analysis_taxonomy_drift"


def test_the_written_document_carries_a_real_timestamp() -> None:
    summary = summarise_substitutions(
        _subs(("M", "f", "v")),
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert summary is not None
    assert isinstance(summary["recorded_at"], datetime)
    assert summary["recorded_at"].tzinfo is not None


def test_summarise_and_write_targets_the_sibling_collection() -> None:
    written: dict[str, Any] = {}

    class Db(dict):
        def __getitem__(self, name):
            written["name"] = name
            return written.setdefault("collection", FakeCollection(name))

    class Failures:
        name = "ai26__analysis_failures"
        database = Db()

    result = summarise_and_write(
        Failures(),
        _subs(("CriticalAIObject", "types", "system")),
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert result is not None
    assert written["name"] == "ai26__analysis_taxonomy_drift"


def test_nothing_is_written_when_nothing_was_coerced() -> None:
    class Failures:
        name = "ai26__analysis_failures"

        @property
        def database(self):  # pragma: no cover - must never be reached
            raise AssertionError("no database access should happen for an empty drain")

    assert (
        summarise_and_write(
            Failures(), [], project_id="ai26", run_id="r1", codebook_revision="cb1", cycle_id="c1"
        )
        is None
    )


def test_the_summary_is_json_serialisable() -> None:
    """It is written to Mongo and echoed in the run log; a datetime is fine, an object is not."""
    import json

    summary = summarise_substitutions(
        _subs(("M", "f", "v")),
        project_id="ai26",
        run_id="r1",
        codebook_revision="cb1",
        cycle_id="c1",
    )
    assert summary is not None
    payload = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in summary.items()}
    json.dumps(payload)
