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
