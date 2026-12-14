"""Analysis selects one unified tag at a time (#324).

The owner's export rule is one tag per view (all AI content, all Finnish content), and the tag must be part
of the query. Filtering after a capped scan would shrink the eligible population silently: "no AI records"
and "the AI records were beyond the first N" would look identical.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.ai26_items import VALID_TAGS, iter_records


class FakeCollection:
    def __init__(self):
        self.queries: list[dict] = []
        self.projections: list[dict] = []

    def find(self, query, projection):
        self.queries.append(query)
        self.projections.append(projection)
        return FakeCursor()


class FakeCursor:
    def sort(self, *_args, **_kwargs):
        return self

    def limit(self, *_args, **_kwargs):
        return self

    def __iter__(self):
        return iter([])


def test_no_tag_keeps_the_existing_query_unchanged():
    collection = FakeCollection()
    list(iter_records(collection, scan=10))
    assert "tags" not in collection.queries[0]


def test_a_tag_is_part_of_the_query_not_a_post_filter():
    collection = FakeCollection()
    list(iter_records(collection, scan=10, tag="AI"))
    assert collection.queries[0]["tags"] == "AI"


def test_every_canonical_tag_is_accepted():
    for tag in VALID_TAGS:
        collection = FakeCollection()
        list(iter_records(collection, scan=5, tag=tag))
        assert collection.queries[0]["tags"] == tag


def test_an_unknown_tag_is_refused_rather_than_ignored():
    with pytest.raises(ValueError, match="unknown tag"):
        list(iter_records(FakeCollection(), scan=5, tag="XX"))


def test_the_other_eligibility_rules_survive_a_tag_filter():
    """A tag narrows the population; it does not relax readiness, window or text-only rules."""
    collection = FakeCollection()
    list(iter_records(collection, scan=10, tag="FI"))
    query = collection.queries[0]
    assert query["handoff.status"] == "ready"
    assert "handoff.published_at" in query
    assert query["content.media_references.0"] == {"$exists": False}
