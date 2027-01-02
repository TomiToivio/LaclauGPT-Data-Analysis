"""The collection boundary in the Collection -> Analysis handoff query (#899).

`project_id` is shared by every collection in a study, so a scoped or test collection sits
beside the production one and satisfies every other eligibility condition. Measured on
NoöPunk 2026-12-11: `ai26` held 34,608 records, `ai26_tiktok_multimodal_test` held 40, and
11 of those 40 were `ready`, over 300 characters and therefore indistinguishable from
production work to a query that ignores `collection_id`.

These tests pin two properties:

1. Asking for a collection scopes to it.
2. Not asking changes nothing, so no existing caller's selection moves silently.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from laclaugpt_data_analysis.distributed_worker import ready_handoff_query  # noqa: E402


def test_collection_scope_is_added_when_asked_for():
    query = ready_handoff_query(project_id="ai26", collection_id="ai26")

    assert query["collection_id"] == "ai26"
    assert query["project_id"] == "ai26"
    assert query["handoff.status"] == "ready"


def test_a_test_collection_is_distinguishable_from_the_production_one():
    production = ready_handoff_query(project_id="ai26", collection_id="ai26")
    test_scoped = ready_handoff_query(
        project_id="ai26", collection_id="ai26_tiktok_multimodal_test"
    )

    # The only difference is the field that separates them; without it the two queries are equal,
    # which is exactly the defect #899 reports.
    assert production != test_scoped
    assert production["collection_id"] != test_scoped["collection_id"]


def test_default_is_unchanged_and_still_matches_every_collection():
    query = ready_handoff_query(project_id="ai26")

    # No collection key at all: existing callers keep their current, project-wide semantics.
    assert "collection_id" not in query


def test_blank_collection_scope_is_treated_as_unset():
    for blank in ("", "   ", None):
        query = ready_handoff_query(project_id="ai26", collection_id=blank)
        assert "collection_id" not in query, blank


def test_collection_scope_composes_with_the_platform_filters():
    query = ready_handoff_query(
        project_id="ai26",
        collection_id="ai26",
        platform="bluesky",
        exclude_platforms=["x"],
    )

    assert query["collection_id"] == "ai26"
    assert query["source.platform"] == {"$in": ["bluesky"], "$nin": ["x"]}


def test_collection_scope_composes_with_date_bounds():
    query = ready_handoff_query(
        project_id="ai26",
        collection_id="ai26",
        not_before="2023-01-01T00:00:00Z",
        before="2026-12-12T00:00:00Z",
    )

    assert query["collection_id"] == "ai26"
    assert query["handoff.published_at"] == {
        "$gt": "2023-01-01T00:00:00Z",
        "$lt": "2026-12-12T00:00:00Z",
    }


# --- env wiring: LACLAUGPT_COLLECTION_ID -> MongoCollectionHandoff.readers ---


class _FakeCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def sort(self, *args, **kwargs):
        return self

    def skip(self, n):
        return self

    def limit(self, n):
        self._rows = self._rows[:n]
        return self

    def __iter__(self):
        return iter(self._rows)


class _FakeCollection:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def find(self, query, projection=None):
        return _FakeCursor(self.rows)

    def find_one(self, query, projection=None):
        return self.rows[0] if self.rows else None


class _FakeDB:
    def __init__(self):
        self._cols = {}

    def __getitem__(self, name):
        if name not in self._cols:
            self._cols[name] = _FakeCollection()
        return self._cols[name]


class _FakeMongoClient:
    def __init__(self):
        self._dbs = {}

    def __getitem__(self, name):
        if name not in self._dbs:
            self._dbs[name] = _FakeDB()
        return self._dbs[name]


class _Settings:
    mongo_url = "mongodb://fake:27017"
    mongo_database = "fake"
    project_id = "ai26"


def _make_handoff(monkeypatch, rows=()):
    from laclaugpt_data_analysis import distributed_worker as dw
    from laclaugpt_data_analysis.distributed_worker import handoff as handoff_module

    monkeypatch.setattr(handoff_module, "mongo_client", lambda url: _FakeMongoClient())
    monkeypatch.setattr(handoff_module, "collection_records_name", lambda settings: "records")
    handoff = dw.MongoCollectionHandoff(_Settings())
    handoff.collection = _FakeCollection(rows=rows)
    return dw, handoff


def test_init_reads_collection_id_from_env(monkeypatch):
    monkeypatch.setenv("LACLAUGPT_COLLECTION_ID", "  ai26  ")
    _, handoff = _make_handoff(monkeypatch)

    assert handoff.collection_id == "ai26"


def test_init_leaves_collection_unscoped_when_env_unset(monkeypatch):
    monkeypatch.delenv("LACLAUGPT_COLLECTION_ID", raising=False)
    _, handoff = _make_handoff(monkeypatch)

    assert handoff.collection_id is None


def _capture_collection_id(monkeypatch, rows, call):
    from laclaugpt_data_analysis.distributed_worker import handoff as handoff_module

    captured: dict = {}

    def fake_query(**kwargs):
        captured.update(kwargs)
        return {"project_id": kwargs.get("project_id"), "handoff.status": "ready"}

    monkeypatch.setattr(handoff_module, "ready_handoff_query", fake_query)
    monkeypatch.setattr(handoff_module.tiktok_pilot, "scoped_query", lambda q, run_id: q)
    _, handoff = _make_handoff(monkeypatch, rows=rows)
    handoff.collection_id = "ai26"
    handoff.media_capability = "text"
    handoff.max_age_days = 0
    handoff.claim_exclude_platforms = ()
    call(handoff)
    return captured.get("collection_id")


def test_ready_handoffs_passes_collection_id(monkeypatch):
    captured = _capture_collection_id(
        monkeypatch,
        rows=[{"handoff": {"handoff_key": "k1"}}],
        call=lambda h: h.ready_handoffs("run1", limit=1),
    )

    assert captured == "ai26"


def test_oldest_ready_handoffs_passes_collection_id(monkeypatch):
    captured = _capture_collection_id(
        monkeypatch,
        rows=[{"handoff": {"handoff_key": "k1"}}],
        call=lambda h: h.oldest_ready_handoffs("run1", limit=1),
    )

    assert captured == "ai26"
