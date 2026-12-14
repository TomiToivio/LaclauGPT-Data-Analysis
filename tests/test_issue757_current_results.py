"""Issue #757: a source_url with several result rows has exactly one current row.

The store appends a re-analysis under a new idempotency key when generation settings change,
so raw result rows are not documents. These tests pin the read-side selector: newest row per
source_url, deterministic tie-break, explicit selection metadata and no writes.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from laclaugpt_data_analysis.result_selection import select_current_results


class _Collection:
    def __init__(self, documents: list[dict]) -> None:
        self.documents = documents
        self.pipelines: list[list[dict]] = []

    def aggregate(self, pipeline, **kwargs):  # noqa: ANN001 - tiny pymongo stand-in
        self.pipelines.append(pipeline)
        return iter(self.documents)


def _row(source: str, created, row_id: str, text: str = "x") -> dict:
    return {
        "_id": row_id,
        "source_url": source,
        "created_at": created,
        "result": {"content": {"text": text}},
        "provenance": {},
        "generation_fingerprint": f"fp-{row_id}",
    }


def test_newest_row_per_source_url_is_current_and_older_rows_are_counted():
    documents = [
        _row("https://example.test/a", datetime(2026, 12, 7, 10, tzinfo=UTC), "a-old"),
        _row("https://example.test/a", datetime(2026, 12, 7, 12, tzinfo=UTC), "a-new"),
        _row("https://example.test/b", 1765000000.0, "b-old"),
    ]
    collection = _Collection(documents)

    selected = select_current_results(collection, project_id="ai26", run_id="run-1")

    assert len(selected) == 2
    by_source = {row["source_url"]: row for row in selected}
    assert by_source["https://example.test/a"]["_id"] == "a-new"
    assert by_source["https://example.test/a"]["selection"]["superseded_count"] == 1
    assert by_source["https://example.test/a"]["selection"]["is_current"] is True
    assert by_source["https://example.test/b"]["_id"] == "b-old"
    assert by_source["https://example.test/b"]["selection"]["superseded_count"] == 0


def test_epoch_seconds_and_bson_datetime_are_compared_on_the_same_clock():
    documents = [
        _row("https://example.test/a", 1765000000.0, "epoch"),  # 2025-12-06T08:26:40Z
        _row("https://example.test/a", datetime(2026, 12, 7, 0, tzinfo=UTC), "bson"),
    ]
    selected = select_current_results(_Collection(documents), project_id="ai26")
    assert selected[0]["_id"] == "bson"


def test_equal_timestamps_break_deterministically_by_id():
    when = datetime(2026, 12, 7, 12, tzinfo=UTC)
    documents = [
        _row("https://example.test/a", when, "id-a"),
        _row("https://example.test/a", when, "id-b"),
    ]
    first = select_current_results(_Collection(documents), project_id="ai26")
    second = select_current_results(_Collection(documents), project_id="ai26")
    assert first[0]["_id"] == "id-b"
    assert [row["_id"] for row in first] == [row["_id"] for row in second]


def test_the_aggregation_groups_and_sorts_server_side_and_applies_limit_after_group():
    collection = _Collection(
        [
            _row("https://example.test/a", datetime(2026, 12, 7, tzinfo=UTC), "a"),
            _row("https://example.test/b", datetime(2026, 12, 7, tzinfo=UTC), "b"),
        ]
    )
    select_current_results(collection, project_id="ai26", run_id="run-1", limit=1)

    pipeline = collection.pipelines[0]
    assert any("$group" in stage for stage in pipeline)
    assert any("$sort" in stage for stage in pipeline)
    assert any("$limit" in stage for stage in pipeline)
    assert pipeline[0]["$match"] == {"project_id": "ai26", "run_id": "run-1"}


def test_a_result_without_source_url_fails_closed():
    with pytest.raises(ValueError, match="source_url"):
        select_current_results(
            _Collection([{"_id": "bad", "created_at": datetime.now(UTC)}]),
            project_id="ai26",
        )


def test_the_report_reader_returns_the_newest_analysis_not_both_rows(monkeypatch):
    from types import SimpleNamespace

    from laclaugpt_data_analysis import phase1_laskin_report as report

    class _Database:
        def __getitem__(self, _name):
            return collection

    class _Client:
        def __getitem__(self, _name):
            return _Database()

    collection = _Collection(
        [
            _row(
                "https://example.test/a",
                datetime(2026, 12, 7, 10, tzinfo=UTC),
                "old",
                "old analysis",
            ),
            _row(
                "https://example.test/a",
                datetime(2026, 12, 7, 12, tzinfo=UTC),
                "new",
                "new analysis",
            ),
        ]
    )
    # Give the synthetic rows the canonical sections the decoder needs.
    for row in collection.documents:
        row["result"] = {
            "source": {"platform": "x", "created_at": "2026-12-07T12:00:00Z"},
            "content": {"text": row["result"]["content"]["text"]},
            "analysis": {"status": "analyzed"},
        }

    class _Namespace:
        def mongo_collection(self, _name):
            return "ai26__analysis_results"

    settings = SimpleNamespace(
        project_id="ai26", mongo_database="test", distributed_namespace=_Namespace()
    )
    monkeypatch.setattr(report, "_mongo_client", lambda _settings: _Client())

    records = report.load_analysis_records(settings, run_id="run-1")

    assert len(records) == 1
    assert records[0].content.text == "new analysis"


def test_explicit_empty_source_scope_never_queries_the_project():
    collection = _Collection(
        [_row("https://example.test/a", datetime(2026, 12, 7, tzinfo=UTC), "a")]
    )
    assert select_current_results(collection, project_id="ai26", source_urls=[]) == []
    assert collection.pipelines == []


def test_none_and_nonempty_source_scope_are_distinct():
    collection = _Collection([])
    select_current_results(collection, project_id="ai26", source_urls=None)
    select_current_results(
        collection, project_id="ai26", source_urls=["https://example.test/a"]
    )
    assert collection.pipelines[0][0] == {"$match": {"project_id": "ai26"}}
    assert collection.pipelines[1][0] == {
        "$match": {"project_id": "ai26", "source_url": {"$in": ["https://example.test/a"]}}
    }
