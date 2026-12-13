"""Regression tests for #302: the worker selection must agree with the analysis pool.

The coverage figure counts records with ``handoff.status = "ready"`` AND
``$strLenCP(content.text) >= 300``. Before this change `ready_handoff_query` only filtered on
readiness, so the Laskin worker seeded short stub documents that the pool excludes, and the
published coverage described a different document set than the worker's effort (6,234 pool;
45.8 % analysed; rising ~379/day net).
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.config import Settings
from laclaugpt_data_analysis.distributed_worker import ready_handoff_query


def test_default_query_has_no_text_floor():
    # The bare query shape is unchanged for callers that want every ready record; the
    # deployed worker opts in by passing its configured floor.
    query = ready_handoff_query(project_id="ai26")
    assert query == {"project_id": "ai26", "handoff.status": "ready"}
    assert "content.text" not in query
    assert "$expr" not in query


def test_min_text_chars_applies_the_pool_floor_exactly():
    query = ready_handoff_query(project_id="ai26", min_text_chars=300)
    assert query["content.text"] == {"$type": "string"}
    assert query["$expr"] == {"$gte": [{"$strLenCP": {"$cond": [{"$eq": [{"$type": "$content.text"}, "string"]}, "$content.text", ""]}}, 300]}


def test_text_floor_composes_with_platform_and_date_filters():
    query = ready_handoff_query(
        project_id="ai26",
        platform="x",
        not_before="2026-09-01T00:00:00+00:00",
        min_text_chars=300,
    )
    assert query["source.platform"] == "x"
    assert query["handoff.published_at"] == {"$gt": "2026-09-01T00:00:00+00:00"}
    assert query["content.text"] == {"$type": "string"}
    assert query["$expr"] == {"$gte": [{"$strLenCP": {"$cond": [{"$eq": [{"$type": "$content.text"}, "string"]}, "$content.text", ""]}}, 300]}


def test_text_floor_survives_pilot_scoping():
    from laclaugpt_data_analysis import tiktok_pilot

    base = ready_handoff_query(project_id="ai26", min_text_chars=300)
    scoped = tiktok_pilot.scoped_query(base, run_id="ai26-distributed-001")
    assert "content.text" in scoped
    assert "$expr" in scoped
    assert "$nor" in scoped  # pilot exclusion still applied


def test_zero_floor_disables_the_predicate():
    query = ready_handoff_query(project_id="ai26", min_text_chars=0)
    assert "content.text" not in query
    assert "$expr" not in query


def test_settings_defaults_to_unrestricted_selection():
    # The worker defaults to unrestricted selection; opt in for a dedicated text lane.
    settings = Settings()
    assert settings.claim_min_text_chars == 0
    assert Settings(claim_min_text_chars=0).claim_min_text_chars == 0
    assert Settings(claim_min_text_chars=500).claim_min_text_chars == 500


@pytest.mark.parametrize("floor,expected", [(300, True), (0, False), (1000, True)])
def test_floor_presence_matches_setting(floor, expected):
    query = ready_handoff_query(project_id="ai26", min_text_chars=floor)
    assert ("content.text" in query) is expected
    assert ("$expr" in query) is expected


class _Cursor:
    def sort(self, order):
        return self

    def skip(self, offset):
        return self

    def limit(self, limit):
        return self

    def __iter__(self):
        return iter([])


class _Collection:
    def __init__(self):
        self.query = None

    def find(self, query, projection):
        self.query = query
        return _Cursor()


def test_ready_handoffs_passes_the_worker_floor_into_the_mongo_query():
    # Proves the wiring, not just the pure builder: the selection the worker actually
    # runs carries the pool predicate.
    from laclaugpt_data_analysis.distributed_worker import MongoCollectionHandoff

    handoff = MongoCollectionHandoff.__new__(MongoCollectionHandoff)
    handoff.collection = _Collection()
    handoff.project_id = "ai26"
    handoff.not_before = "2026-09-01T00:00:00+00:00"
    handoff.platform = None
    handoff.before = None
    handoff.min_text_chars = 300
    handoff.ready_handoffs("analysis-run", limit=10)
    query = handoff.collection.query
    assert query is not None
    assert query["content.text"] == {"$type": "string"}
    assert handoff.collection.query["$expr"] == {"$gte": [{"$strLenCP": {"$cond": [{"$eq": [{"$type": "$content.text"}, "string"]}, "$content.text", ""]}}, 300]}


def test_backfill_walk_also_carries_the_floor():
    from laclaugpt_data_analysis.distributed_worker import MongoCollectionHandoff

    handoff = MongoCollectionHandoff.__new__(MongoCollectionHandoff)
    handoff.collection = _Collection()
    handoff.project_id = "ai26"
    handoff.not_before = "2026-09-01T00:00:00+00:00"
    handoff.platform = None
    handoff.min_text_chars = 300
    handoff.oldest_ready_handoffs("analysis-run", limit=10)
    query = handoff.collection.query
    assert query is not None
    assert query["content.text"] == {"$type": "string"}
    assert "$expr" in query


def test_worker_built_without_the_attribute_keeps_old_selection():
    # `__new__`-built handoffs (older tests, backfill helpers) must keep the pre-#302
    # selection rather than crash or silently invent a floor.
    from laclaugpt_data_analysis.distributed_worker import MongoCollectionHandoff

    handoff = MongoCollectionHandoff.__new__(MongoCollectionHandoff)
    handoff.collection = _Collection()
    handoff.project_id = "ai26"
    handoff.not_before = "2026-09-01T00:00:00+00:00"
    handoff.platform = None
    handoff.before = None
    handoff.ready_handoffs("analysis-run", limit=10)
    query = handoff.collection.query
    assert query is not None
    assert "content.text" not in query
    assert "$expr" not in query


def test_ep24_not_filtered_by_ai26_floor():
    assert "$expr" not in ready_handoff_query(project_id="ep24", min_text_chars=300)
