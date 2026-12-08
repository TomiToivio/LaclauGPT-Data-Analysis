"""Claim the newest publication first, and never reach past a week (#775).

Owner decision, 2026-12-08: the pipeline should behave like real-time processing, not like a backlog
drain. The defect this pins is structural, not a matter of throughput: the ready frame was ordered
`(source_priority, published_at DESC)`, so the newest document in a low-priority stratum sat behind
every unread document of the strata above it. Measured on 2026-12-08, 8,006 ready X records had 139
analysed while 4,885 documents of other strata had never been read.

Two knobs, both deployment configuration:

* ``LACLAUGPT_CLAIM_ORDER`` — ``priority`` (default, the pre-#775 order, kept for rollback) or
  ``published_desc`` (recency first, globally).
* ``LACLAUGPT_CLAIM_MAX_AGE_DAYS`` — 0 disables the window; a positive value bounds
  ``handoff.published_at`` so a large backlog cannot pull the pipeline back into the archive.

These tests use a fake collection that records the query and the sort spec, because the defect is in
the shape of the *query* and asserting it there is the only way to prove the order changed.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from laclaugpt_data_analysis import distributed_worker as dw


class RecordingCollection:
    """Captures what the handoff would have asked MongoDB for."""

    def __init__(self, rows: list[dict] | None = None) -> None:
        self.rows = rows or []
        self.queries: list[dict] = []
        self.sorts: list[list[tuple[str, int]]] = []

    def find(self, query, projection=None):  # noqa: ANN001 - mirrors pymongo
        self.queries.append(query)
        return Cursor(self)


class Cursor:
    def __init__(self, collection: RecordingCollection) -> None:
        self.collection = collection
        self._sort: list[tuple[str, int]] = []

    def sort(self, spec):
        self._sort = list(spec)
        self.collection.sorts.append(list(spec))
        return self

    def skip(self, _n):
        return self

    def limit(self, _n):
        return self

    def __iter__(self):
        return iter(self.collection.rows)


def _handoff(claim_order: str | None = None, max_age_days: str | None = None) -> tuple:
    """Build a handoff object without running __init__ (no MongoDB, no relevance gate)."""
    for key, value in (
        ("LACLAUGPT_CLAIM_ORDER", claim_order),
        ("LACLAUGPT_CLAIM_MAX_AGE_DAYS", max_age_days),
    ):
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    handoff = dw.MongoCollectionHandoff.__new__(dw.MongoCollectionHandoff)
    collection = RecordingCollection(
        [{"handoff": {"handoff_key": "k1", "published_at": "2026-12-08T00:00:00+00:00"}}]
    )
    handoff.collection = collection
    handoff.project_id = "ai26"
    handoff.not_before = None
    handoff.platform = None
    handoff.before = None
    handoff.step0_required = False
    handoff.claim_order = (
        str(os.environ.get("LACLAUGPT_CLAIM_ORDER", "priority")).strip().casefold()
    )
    handoff.max_age_days = dw._positive_int(os.environ.get("LACLAUGPT_CLAIM_MAX_AGE_DAYS"))
    return handoff, collection


@pytest.fixture(autouse=True)
def _clean_env():
    before = {
        k: os.environ.get(k) for k in ("LACLAUGPT_CLAIM_ORDER", "LACLAUGPT_CLAIM_MAX_AGE_DAYS")
    }
    yield
    for key, value in before.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def test_default_order_still_sorts_by_stratum_first():
    """Rollback path: unchanged from before #775, so a deployment can revert without a code change."""
    handoff, collection = _handoff(claim_order=None, max_age_days=None)

    handoff.ready_handoffs("run-1", limit=10)

    assert collection.sorts[0] == [
        ("handoff.source_priority", 1),
        ("handoff.published_at", -1),
        ("source_url", 1),
    ]


def test_newest_publication_comes_first_across_strata():
    """The whole point: recency is primary, and the stratum is only a tie-break."""
    handoff, collection = _handoff(claim_order="published_desc", max_age_days=None)

    handoff.ready_handoffs("run-1", limit=10)

    sort = collection.sorts[0]
    assert sort[0] == ("handoff.published_at", -1), "recency must be the primary key"
    assert ("handoff.source_priority", 1) in sort, (
        "the stratum must survive as a deterministic tie-break"
    )
    assert sort.index(("handoff.published_at", -1)) < sort.index(("handoff.source_priority", 1))


def test_the_one_week_window_bounds_the_query():
    handoff, collection = _handoff(claim_order="published_desc", max_age_days="7")

    handoff.ready_handoffs("run-1", limit=10)

    bound = collection.queries[0]["handoff.published_at"]["$gte"]
    parsed = datetime.strptime(bound, "%Y-%m-%dT%H:%M:%S+00:00").replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - parsed
    assert timedelta(days=6, hours=23) < age < timedelta(days=7, minutes=5)


def test_no_window_by_default_and_zero_disables_it():
    for value in (None, "0", "not-a-number", "-3"):
        handoff, collection = _handoff(claim_order="published_desc", max_age_days=value)
        handoff.ready_handoffs("run-1", limit=10)
        assert "handoff.published_at" not in collection.queries[0], (
            f"{value!r} must not bound the query"
        )


def test_the_window_and_the_order_compose():
    handoff, collection = _handoff(claim_order="published_desc", max_age_days="7")

    handoff.ready_handoffs("run-1", limit=5, offset=20)

    assert "$gte" in collection.queries[0]["handoff.published_at"]
    assert collection.sorts[0][0] == ("handoff.published_at", -1)


def test_the_project_and_readiness_filters_are_untouched():
    """A sort change must not widen what is eligible."""
    handoff, collection = _handoff(claim_order="published_desc", max_age_days="7")

    handoff.ready_handoffs("run-1", limit=10)

    query = collection.queries[0]
    assert query["project_id"] == "ai26"
    assert query["handoff.status"] == "ready"


# --- modality capability (#775 step 2) ---------------------------------------------------------


def test_a_text_only_host_does_not_claim_media_work():
    """Laskin skips videos and lets NooPunk/Roihu take them; the document stays in the frame."""
    handoff, collection = _handoff(claim_order="published_desc", max_age_days=None)
    handoff.media_capability = "text"

    handoff.ready_handoffs("run-1", limit=10)

    assert collection.queries[0]["handoff.reason"] == {"$ne": "media_ready"}


def test_a_video_capable_host_claims_everything():
    handoff, collection = _handoff(claim_order="published_desc", max_age_days=None)
    handoff.media_capability = "video"

    handoff.ready_handoffs("run-1", limit=10)

    assert "handoff.reason" not in collection.queries[0]


def test_modality_and_the_window_compose():
    handoff, collection = _handoff(claim_order="published_desc", max_age_days="7")
    handoff.media_capability = "text"

    handoff.ready_handoffs("run-1", limit=5)

    query = collection.queries[0]
    assert query["handoff.reason"] == {"$ne": "media_ready"}
    assert "$gte" in query["handoff.published_at"]
    assert query["handoff.status"] == "ready"
