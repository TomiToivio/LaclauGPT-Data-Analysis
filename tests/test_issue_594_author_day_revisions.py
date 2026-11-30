"""Only one revision of an author-day is current, and it is enforced at the write (#594).

`version`/`supersedes` made history readable but did not stop an older revision being read after a newer one
existed, nor two workers from writing over each other. These tests pin the compare-and-set decision and the
reader's pick, plus the character spans that let a quotation cite one post instead of the whole day.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.author_day import (
    BUILDER_VERSION,
    AggregationError,
    AuthorDay,
    PostFragment,
    current_revision,
    next_revision,
    readable_revisions,
)


def stored(version: int, content_hash: str, *, builder: str = BUILDER_VERSION) -> dict:
    """A stored revision under the *current* builder.

    It used to be pinned to "1.1", which silently turned every "same builder" case into a builder change
    once BUILDER_VERSION was bumped: the test then asserted a no-op against a document the code correctly
    decided to rebuild. A test about "unchanged under the same builder" has to mean the same builder.
    """
    return {
        "id": "ai26:author_day:x:acct:2026-11-30",
        "version": version,
        "content_hash": content_hash,
        "builder_version": builder,
    }


class TestRevisionDecision:
    def test_a_first_revision_is_written_unconditionally(self):
        decision = next_revision("d1", None, "hash-a")

        assert decision.action == "write"
        assert decision.version == 1
        assert decision.filter == {"id": "d1"}

    def test_unchanged_content_under_the_same_builder_is_a_no_op(self):
        decision = next_revision("d1", stored(3, "hash-a"), "hash-a")

        assert decision.action == "skip"
        assert decision.version == 3

    def test_changed_content_bumps_the_version_and_names_what_it_supersedes(self):
        decision = next_revision("d1", stored(3, "hash-a"), "hash-b")

        assert decision.action == "write"
        assert decision.version == 4
        assert decision.supersedes == "hash-a"

    def test_the_write_is_conditional_on_the_revision_the_writer_read(self):
        decision = next_revision("d1", stored(3, "hash-a"), "hash-b")

        assert decision.filter == {"id": "d1", "version": 3, "content_hash": "hash-a"}

    def test_a_new_builder_rebuilds_the_same_content(self):
        decision = next_revision(
            "d1", stored(3, "hash-a", builder="1.0"), "hash-a", builder_version="1.1"
        )

        assert decision.action == "write"
        assert decision.version == 4

    def test_a_stored_revision_without_a_version_is_refused_rather_than_guessed(self):
        with pytest.raises(AggregationError):
            next_revision("d1", {"id": "d1", "content_hash": "hash-a"}, "hash-b")


class TestCompareAndSet:
    def test_two_writers_reading_the_same_version_cannot_both_write(self):
        """The second writer's filter matches nothing, which is a retry rather than a lost update."""
        collection = {"d1": stored(3, "hash-a")}

        def apply(expected: dict, payload: dict, key: str = "d1") -> bool:
            row = collection.get(key)
            if row is None or any(
                row.get(field) != value for field, value in expected.items() if field != "id"
            ):
                return False
            collection[key] = payload
            return True

        first = next_revision("d1", collection["d1"], "hash-b")
        second = next_revision("d1", collection["d1"], "hash-c")

        assert apply(first.filter, stored(first.version, "hash-b")) is True
        # The second writer still believes the base is version 3; it must not overwrite version 4.
        assert apply(second.filter, stored(second.version, "hash-c")) is False
        assert collection["d1"]["version"] == 4
        assert collection["d1"]["content_hash"] == "hash-b"


class TestCurrentRevision:
    def test_the_highest_version_is_current(self):
        documents = [stored(2, "hash-b"), stored(1, "hash-a"), stored(3, "hash-c")]

        current = current_revision(documents)

        assert current["version"] == 3
        assert current["conflict"] is False

    def test_two_writers_at_the_same_version_are_reported_not_hidden(self):
        documents = [stored(4, "hash-b"), stored(4, "hash-a")]

        current = current_revision(documents)

        assert current["conflict"] is True
        assert current["conflict_hashes"] == ["hash-a", "hash-b"]
        assert current["content_hash"] == "hash-a"  # deterministic, not arrival order

    def test_history_is_readable_but_marked_superseded(self):
        history = readable_revisions([stored(1, "hash-a"), stored(2, "hash-b")])

        assert [row["superseded"] for row in history] == [False, True]

    def test_no_revisions_is_an_error_not_an_empty_current(self):
        with pytest.raises(AggregationError):
            current_revision([])


class TestPostSpans:
    @staticmethod
    def day() -> AuthorDay:
        document = AuthorDay(
            document_id="d1",
            project_id="ai26",
            platform="x",
            account_id="acct",
            day="2026-11-30",
            timezone="UTC",
        )
        document.posts = [
            PostFragment(
                post_id="p1",
                source_url="https://example.invalid/1",
                created_at="2026-11-30T08:00:00Z",
                text="First post about AI.",
            ),
            PostFragment(
                post_id="p2",
                source_url="https://example.invalid/2",
                created_at="2026-11-30T09:00:00Z",
                text="Second post, quoting someone.",
                kind="quote",
            ),
            PostFragment(
                post_id="p3",
                source_url="https://example.invalid/3",
                created_at="2026-11-30T10:00:00Z",
                text="RT @someone: their words",
                kind="repost",
            ),
        ]
        return document

    def test_every_span_slices_exactly_that_post(self):
        document = self.day()
        text, spans = document.composed()

        for span in spans:
            assert text[span["start"] : span["end"]] == document.text_of(span["post_id"])

    def test_spans_do_not_overlap_and_are_in_post_order(self):
        _text, spans = self.day().composed()

        assert [span["post_id"] for span in spans] == ["p1", "p2", "p3"]
        for earlier, later in zip(spans, spans[1:], strict=False):
            assert earlier["end"] <= later["start"]

    def test_a_quotation_can_cite_one_post_rather_than_the_day(self):
        document = self.day()
        _text, spans = document.composed()
        second = next(span for span in spans if span["post_id"] == "p2")

        assert document.text_of("p2") == "Second post, quoting someone."
        assert second["length"] == len("Second post, quoting someone.")

    def test_a_repost_is_amplification_while_a_quote_keeps_the_author_claim(self):
        # A quote post carries the author's own commentary beside someone else's words, so the *post* is a claim;
        # a pure repost is amplification and is not attributed to this author.
        _text, spans = self.day().composed()

        assert [span["author_claim"] for span in spans] == [True, True, False]

    def test_the_document_carries_the_spans_so_a_reader_does_not_recompute_them(self):
        payload = self.day().to_document()

        assert [span["post_id"] for span in payload["post_spans"]] == ["p1", "p2", "p3"]
        assert payload["text"][
            payload["post_spans"][0]["start"] : payload["post_spans"][0]["end"]
        ] == ("First post about AI.")
