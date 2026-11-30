"""A citation must name words, and a revision must not go backwards (#594).

Two gaps were left open on this issue and both are Analysis-side:

* a stage that returned "chars 812–874 support this" could only be resolved to *one of the posts in the
  document* — the whole message had to be quoted, because the composed text carried no span mapping;
* the builder read the stored version, added one, and wrote with an unconditional `$set`, so two builders
  that read the same revision both wrote `N + 1` and a slow one could move `version` backwards.

The tests below pin the offset arithmetic (where an off-by-one silently attributes a quote to the wrong
post) and the compare-and-set (where a lost race silently discards someone's revision).
"""

from __future__ import annotations

from typing import Any

import pytest

from laclaugpt_data_analysis.author_day import build_author_days, locate
from laclaugpt_data_analysis.author_day_store import current_revision, publish_revision


def _record(
    *,
    created_at: str = "2026-11-10T10:00:00Z",
    text: str = "a post",
    post_id: str = "p1",
) -> dict:
    return {
        "project_id": "ai26",
        "arena": "elites",
        "source_url": f"https://example.invalid/{post_id}",
        "source_native_ids": {"document_id": post_id},
        "content": {"text": text, "language": "en"},
        "source": {
            "platform": "x",
            "author": "alice",
            "author_fullname": "Alice A",
            "created_at": created_at,
            "collected_at": "2026-11-10T11:00:00Z",
            "parent_source_url": "",
            "raw_metadata": {"mentions": [], "hashtags": []},
        },
    }


class TestSpansNameWords:
    def test_the_text_is_byte_identical_to_what_the_document_published_before(self) -> None:
        docs = build_author_days(
            [
                _record(post_id="p1", created_at="2026-11-10T08:00:00Z", text="first claim"),
                _record(post_id="p2", created_at="2026-11-10T09:00:00Z", text="second claim"),
            ]
        )
        document = docs[0].to_document()

        assert document["text"] == docs[0].compose_text()
        assert "<<post id=p1" in document["text"] and "<<post id=p2" in document["text"]

    def test_each_span_covers_exactly_its_own_post_text(self) -> None:
        docs = build_author_days(
            [
                _record(post_id="p1", created_at="2026-11-10T08:00:00Z", text="first claim"),
                _record(post_id="p2", created_at="2026-11-10T09:00:00Z", text="second claim"),
            ]
        )
        document = docs[0].to_document()

        assert [span["post_id"] for span in document["spans"]] == ["p1", "p2"]
        for span in document["spans"]:
            quoted = document["text"][span["start"] : span["end"]]
            assert quoted in {"first claim", "second claim"}, quoted

    def test_an_offset_resolves_to_a_post_and_an_offset_inside_it(self) -> None:
        docs = build_author_days(
            [
                _record(post_id="p1", created_at="2026-11-10T08:00:00Z", text="first claim"),
                _record(post_id="p2", created_at="2026-11-10T09:00:00Z", text="second claim"),
            ]
        )
        document = docs[0].to_document()
        span = document["spans"][1]

        # "second claim" — point at the "c" of "claim".
        hit = locate(document["spans"], span["start"] + 7)

        assert hit == {"post_id": "p2", "offset": 7}
        assert document["text"][span["start"] + 7] == "c"

    def test_an_offset_in_a_delimiter_is_not_quotable(self) -> None:
        """The delimiter carries the post id and url; it is not the author's words."""
        docs = build_author_days([_record(post_id="p1", text="only claim")])
        document = docs[0].to_document()
        span = document["spans"][0]

        assert locate(document["spans"], span["start"] - 3) is None
        assert locate(document["spans"], -1) is None

    def test_chunks_carry_their_spans_and_their_place_in_the_document(self) -> None:
        records = [
            _record(
                post_id=f"p{index}", text="x" * 900, created_at=f"2026-11-10T{index:02d}:00:00Z"
            )
            for index in range(20)
        ]
        document = build_author_days(records, max_chars=4_000)[0].to_document(max_chars=4_000)

        assert len(document["chunks"]) > 1
        for chunk in document["chunks"]:
            assert {span["post_id"] for span in chunk["spans"]} == set(chunk["post_ids"])
            assert chunk["start"] <= chunk["end"]
            assert chunk["start"] == min(span["start"] for span in chunk["spans"])
            # Every offset in the chunk resolves, through the document's own map.
            assert locate(document["spans"], chunk["start"]) is not None

    def test_the_chunk_map_is_a_partition_of_the_document_map(self) -> None:
        records = [
            _record(
                post_id=f"p{index}", text="y" * 700, created_at=f"2026-11-10T{index:02d}:00:00Z"
            )
            for index in range(12)
        ]
        document = build_author_days(records, max_chars=2_000)[0].to_document(max_chars=2_000)

        from_chunks = [span for chunk in document["chunks"] for span in chunk["spans"]]
        assert sorted(from_chunks, key=lambda s: s["start"]) == sorted(
            document["spans"], key=lambda s: s["start"]
        )


class _Result:
    def __init__(self, matched_count: int) -> None:
        self.matched_count = matched_count


class DuplicateKeyError(Exception):
    """Stands in for pymongo's; the store recognises it by name, not by import."""


class FakeCollection:
    """An in-memory collection that enforces the one rule that matters: (id, version) is the CAS key."""

    def __init__(self) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.inserts = 0
        self.contested = False

    def find_one(self, query: dict, projection: dict | None = None) -> dict | None:
        document = self.documents.get(query.get("id", ""))
        return dict(document) if document else None

    def insert_one(self, document: dict) -> None:
        self.inserts += 1
        if document["id"] in self.documents or self.contested:
            raise DuplicateKeyError("duplicate id")
        self.documents[document["id"]] = dict(document)

    def update_one(self, query: dict, update: dict) -> _Result:
        current = self.documents.get(query["id"])
        if current is None:
            return _Result(0)
        if current["version"] != query.get("version"):
            return _Result(0)
        self.documents[query["id"]] = {**current, **update["$set"]}
        return _Result(1)


def _payload(version_hash: str = "hash-1", document_id: str = "ad-1") -> dict:
    return {"id": document_id, "payload_hash": version_hash, "posts": ["p1"]}


class TestARevisionCannotGoBackwards:
    def test_the_first_revision_is_inserted(self) -> None:
        collection = FakeCollection()

        published = publish_revision(collection, _payload(), expected_version=0)

        assert published.status == "inserted"
        assert published.written
        assert current_revision(collection, "ad-1")["version"] == 1

    def test_a_second_writer_that_read_the_same_version_cannot_overwrite_the_first(self) -> None:
        collection = FakeCollection()
        publish_revision(collection, _payload("hash-1"), expected_version=0)

        # Both builders read version 1; the first advances it to 2, the second must lose.
        assert (
            publish_revision(collection, _payload("hash-2"), expected_version=1).status
            == "advanced"
        )
        lost = publish_revision(collection, _payload("hash-3"), expected_version=1)

        assert lost.status == "superseded"
        assert not lost.written
        assert current_revision(collection, "ad-1")["payload_hash"] == "hash-2"
        assert current_revision(collection, "ad-1")["version"] == 2

    def test_a_rerun_of_the_same_content_is_idempotent_not_contention(self) -> None:
        collection = FakeCollection()
        publish_revision(collection, _payload("hash-1"), expected_version=0)

        again = publish_revision(collection, _payload("hash-1"), expected_version=0)

        assert again.status == "unchanged"
        assert not again.written
        assert current_revision(collection, "ad-1")["version"] == 1

    def test_two_first_writers_do_not_both_insert(self) -> None:
        collection = FakeCollection()
        collection.contested = True  # the other writer got there between our read and insert

        published = publish_revision(collection, _payload(), expected_version=0)

        assert published.status == "superseded"
        assert not published.written

    def test_a_missing_document_is_a_stale_expected_version_not_a_silent_insert(self) -> None:
        """If we believe we are updating but nothing is there, that is a race, not permission to write."""
        published = publish_revision(FakeCollection(), _payload(), expected_version=3)

        assert published.status == "superseded"
        assert not published.written


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_the_document_has_exactly_one_span_key() -> None:
    """#594: three aliases for one list let a reader pick the one that drifted."""
    document = build_author_days([_record(post_id="p1"), _record(post_id="p2")])[0].to_document()

    assert "spans" in document
    assert "text_spans" not in document
    assert "post_spans" not in document
    for chunk in document["chunks"]:
        assert "spans" in chunk
        assert "text_spans" not in chunk


def test_the_schema_version_records_the_span_key_change() -> None:
    document = build_author_days([_record(post_id="p1")])[0].to_document()

    assert document["schema_version"] == "1.2.0"
