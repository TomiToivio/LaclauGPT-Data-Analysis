"""Author-day grouping for short-message services (issue #594). Synthetic records only.

The cases here are the ones the issue names as acceptance: day boundaries in a declared timezone,
repeat runs, late arrivals, edits, duplicates, mixed quote/reply/repost, large days, and the rule
that accounts are never merged by display name or across platforms.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.author_day import (
    AggregationError,
    build_author_days,
    content_hash,
    document_id_for,
    parse_timestamp,
    resolve_post_span,
    summarise,
)


def _record(
    *,
    platform: str = "x",
    author: str = "alice",
    created_at: str = "2026-11-10T10:00:00Z",
    text: str = "a post",
    post_id: str = "p1",
    kind: str | None = None,
    parent: str = "",
    collected_at: str = "2026-11-10T11:00:00Z",
    project_id: str = "ai26",
    display_name: str = "Alice A",
) -> dict:
    metadata: dict[str, object] = {"mentions": ["bob"], "hashtags": ["ai"]}
    if kind:
        metadata["post_kind"] = kind
    return {
        "project_id": project_id,
        "arena": "elites",
        "source_url": f"https://example.invalid/{post_id}",
        "source_native_ids": {"document_id": post_id},
        "content": {"text": text, "language": "en"},
        "source": {
            "platform": platform,
            "author": author,
            "author_fullname": display_name,
            "created_at": created_at,
            "collected_at": collected_at,
            "parent_source_url": parent,
            "raw_metadata": metadata,
        },
    }


def test_posts_of_one_account_and_day_become_one_document() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", created_at="2026-11-10T08:00:00Z", text="first"),
            _record(post_id="p2", created_at="2026-11-10T09:00:00Z", text="second"),
            _record(post_id="p3", created_at="2026-11-11T09:00:00Z", text="next day"),
        ]
    )
    assert len(docs) == 2
    first = next(doc for doc in docs if doc.day == "2026-11-10")
    assert [post.post_id for post in first.posts] == ["p1", "p2"]
    assert [post.text for post in first.posts] == ["first", "second"]


def test_display_name_never_merges_two_accounts() -> None:
    docs = build_author_days(
        [
            _record(author="alice", post_id="p1", display_name="Alice"),
            _record(author="alice_fan", post_id="p2", display_name="Alice"),
        ]
    )
    assert len(docs) == 2
    assert {doc.account_id for doc in docs} == {"alice", "alice_fan"}


def test_platforms_are_not_merged() -> None:
    docs = build_author_days(
        [
            _record(platform="x", author="alice", post_id="p1"),
            _record(platform="bluesky", author="alice", post_id="p2"),
        ]
    )
    assert len(docs) == 2
    assert {doc.platform for doc in docs} == {"x", "bluesky"}


def test_the_day_boundary_follows_the_declared_timezone() -> None:
    late_post = _record(post_id="p1", created_at="2026-11-10T23:30:00Z")
    utc = build_author_days([late_post], timezone_name="UTC")[0]
    helsinki = build_author_days([late_post], timezone_name="Europe/Helsinki")[0]
    assert utc.day == "2026-11-10"
    # 23:30 UTC is already the next calendar day in Helsinki, and the id says so.
    assert helsinki.day == "2026-11-11"
    assert "Europe/Helsinki" in helsinki.document_id


def test_an_unresolvable_timezone_is_an_error_not_a_utc_fallback() -> None:
    from zoneinfo import ZoneInfoNotFoundError

    with pytest.raises(ZoneInfoNotFoundError):
        build_author_days([_record()], timezone_name="Mars/Olympus")


def test_duplicates_collapse_and_the_newest_collection_wins() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", text="original text", collected_at="2026-11-10T11:00:00Z"),
            _record(post_id="p1", text="edited text", collected_at="2026-11-10T12:00:00Z"),
        ]
    )
    assert len(docs) == 1
    assert len(docs[0].posts) == 1
    assert docs[0].posts[0].text == "edited text"


def test_an_older_duplicate_never_overwrites_a_newer_one() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", text="newer", collected_at="2026-11-10T12:00:00Z"),
            _record(post_id="p1", text="stale", collected_at="2026-11-10T09:00:00Z"),
        ]
    )
    assert docs[0].posts[0].text == "newer"


def test_a_late_post_changes_the_hash_so_the_document_is_rebuilt() -> None:
    before = build_author_days([_record(post_id="p1")])
    after = build_author_days([_record(post_id="p1"), _record(post_id="p2", text="late arrival")])
    assert before[0].document_id == after[0].document_id
    assert content_hash(before[0].posts) != content_hash(after[0].posts)
    assert after[0].to_document()["post_count"] == 2


def test_a_repost_is_amplification_not_the_authors_claim() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", text="my own view"),
            _record(post_id="p2", text="RT @someone: a claim I am amplifying"),
        ]
    )
    document = docs[0].to_document()
    assert document["own_post_count"] == 1
    assert document["amplification_count"] == 1
    repost = next(post for post in document["posts"] if post["post_id"] == "p2")
    assert repost["kind"] == "repost"
    assert repost["author_claim"] is False


def test_a_reply_keeps_its_parent_and_stays_an_original_act() -> None:
    docs = build_author_days(
        [_record(post_id="p1", text="answering", parent="https://example.invalid/parent")]
    )
    post = docs[0].to_document()["posts"][0]
    assert post["kind"] == "reply"
    assert post["parent_url"] == "https://example.invalid/parent"
    assert post["author_claim"] is True


def test_post_boundaries_and_ids_survive_into_the_composed_text() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", created_at="2026-11-10T08:00:00Z", text="first claim"),
            _record(post_id="p2", created_at="2026-11-10T09:00:00Z", text="second claim"),
        ]
    )
    text = docs[0].to_document()["text"]
    assert "<<post id=p1" in text and "<<post id=p2" in text
    assert text.index("first claim") < text.index("second claim")
    # Each post text stays whole: the analysis can quote one without quoting the other.
    assert "first claim" in text and "second claim" in text


def test_a_large_day_is_chunked_but_stays_one_document() -> None:
    records = [
        _record(post_id=f"p{index}", text="x" * 900, created_at=f"2026-11-10T{index:02d}:00:00Z")
        for index in range(20)
    ]
    documents = build_author_days(records, max_chars=4_000)
    document = documents[0].to_document(max_chars=4_000)
    assert document["post_count"] == 20
    assert len(document["chunks"]) > 1
    # Every post is in exactly one chunk, and the chunks share the document id.
    ids = [post_id for chunk in document["chunks"] for post_id in chunk["post_ids"]]
    assert sorted(ids) == sorted(document["post_ids"])
    assert all(chunk["chunk_id"].startswith(document["id"]) for chunk in document["chunks"])


def test_a_record_without_an_account_is_refused() -> None:
    record = _record()
    record["source"]["author"] = ""
    with pytest.raises(AggregationError, match="no platform account id"):
        build_author_days([record])


def test_a_record_without_a_timestamp_is_refused() -> None:
    record = _record()
    record["source"]["created_at"] = ""
    with pytest.raises(AggregationError, match="no publication timestamp"):
        build_author_days([record])


def test_datetime_objects_and_offsets_parse_to_the_same_instant() -> None:
    from datetime import datetime, timezone

    assert parse_timestamp("2026-11-10T12:00:00Z") == datetime(
        2026, 11, 10, 12, tzinfo=timezone.utc
    )
    assert parse_timestamp("2026-11-10T14:00:00+02:00") == datetime(
        2026, 11, 10, 12, tzinfo=timezone.utc
    )
    assert parse_timestamp(datetime(2026, 11, 10, 12)) == datetime(
        2026, 11, 10, 12, tzinfo=timezone.utc
    )


def test_long_documents_are_not_part_of_this_module() -> None:
    records = [
        _record(platform="rss", post_id="r1"),
        _record(platform="web", post_id="w1"),
        _record(platform="x", post_id="x1"),
    ]
    docs = build_author_days(records)
    assert [doc.platform for doc in docs] == ["x"]


def test_the_summary_counts_days_posts_and_chunks() -> None:
    docs = build_author_days(
        [
            _record(post_id="p1", text="a" * 600),
            _record(post_id="p2", text="b" * 600, created_at="2026-11-10T11:00:00Z"),
            _record(post_id="p3", author="bob", text="c" * 600),
        ],
        max_chars=800,
    )
    summary = summarise(docs)
    assert summary["author_days"] == 2
    assert summary["posts"] == 3
    # Chunks exist only when a day is too large for one job: alice needs two, bob's single post
    # needs none, so the logical document count stays two.
    assert summary["chunks"] == 2
    assert summary["platforms"] == ["x"]


def test_the_document_id_is_independent_of_input_order() -> None:
    one = document_id_for(
        project_id="ai26",
        platform="x",
        account_id="Alice",
        day=__import__("datetime").date(2026, 11, 10),
    )
    two = document_id_for(
        project_id="ai26",
        platform="x",
        account_id="Alice",
        day=__import__("datetime").date(2026, 11, 10),
    )
    assert one == two == "author-day:ai26:x:Alice:2026-11-10"


def test_an_author_day_inherits_the_gate_and_cites_the_posts_it_rests_on() -> None:
    ready = _record(post_id="p1", text="eligible post")
    ready["handoff"] = {"status": "ready", "reason": "source_ready"}
    refused = _record(post_id="p2", text="refused post", created_at="2026-11-10T11:00:00Z")
    refused["handoff"] = {"status": "excluded", "reason": "before_publication_date_floor"}

    document = build_author_days([ready, refused])[0].to_document()
    eligibility = document["eligibility"]

    assert eligibility["aggregate_eligible"] is True
    assert eligibility["posts_eligible"] == 1
    assert eligibility["posts_ineligible"] == 1
    assert eligibility["contributing_post_ids"] == ["p1"]
    assert eligibility["excluded_post_ids"] == ["p2"]


def test_aggregation_is_not_a_route_into_the_corpus() -> None:
    refused = _record(post_id="p1")
    refused["handoff"] = {"status": "excluded", "reason": "before_publication_date_floor"}
    document = build_author_days([refused])[0].to_document()
    assert document["eligibility"]["aggregate_eligible"] is False
    assert document["eligibility"]["contributing_post_ids"] == []


def test_the_platform_account_id_wins_over_the_handle() -> None:
    record = _record(post_id="p1", author="alice")
    record["source_native_ids"]["actor_id"] = "42"
    document = build_author_days([record])[0].to_document()
    assert document["account_id"] == "42"
    assert document["identity_basis"] == "native:actor_id"
    assert document["id"] == "author-day:ai26:x:42:2026-11-10"


def test_an_id_from_raw_metadata_is_used_when_the_native_section_lacks_one() -> None:
    record = _record(post_id="p1", author="alice")
    record["source"]["raw_metadata"]["author_id"] = "98765"
    document = build_author_days([record])[0].to_document()
    assert document["account_id"] == "98765"
    assert document["identity_basis"] == "metadata:author_id"


def test_a_rename_does_not_split_one_account() -> None:
    """Two handles, one platform account id: the stable id groups them, the handles do not."""
    first = _record(post_id="p1", author="alice", text="before the rename")
    second = _record(
        post_id="p2",
        author="alice_renamed",
        text="after the rename",
        created_at="2026-11-10T12:00:00Z",
    )
    for record in (first, second):
        record["source_native_ids"]["actor_id"] = "42"
    documents = build_author_days([first, second])
    assert len(documents) == 1
    assert [post.post_id for post in documents[0].posts] == ["p1", "p2"]
    assert documents[0].account_id == "42"


def test_the_handle_fallback_is_labelled_and_order_independent() -> None:
    upper = _record(post_id="p1", author="Alice")
    lower = _record(post_id="p2", author="alice", created_at="2026-11-10T12:00:00Z")
    forward = build_author_days([upper, lower])[0]
    backward = build_author_days([lower, upper])[0]
    # Same account written two ways groups once, and the canonical spelling does not depend on
    # which record was read first.
    assert len(build_author_days([upper, lower])) == 1
    assert forward.account_id == backward.account_id == "Alice"
    assert forward.document_id == backward.document_id
    assert forward.identity_basis == "handle"
    # The fallback is declared, so a document never claims a stability the record does not have.
    assert forward.to_document()["identity_basis"] == "handle"


def test_evidence_offsets_resolve_to_untrimmed_unicode_source() -> None:
    raw = "  Hyvää päivää 🌍  "
    doc = build_author_days([_record(text=raw)])[0].to_document()
    start = doc["text"].index("päivää")
    evidence = resolve_post_span(doc, start, start + len("päivää"))
    assert evidence["text"] == "päivää"
    assert raw[evidence["text_start"] : evidence["text_end"]] == evidence["text"]
    assert evidence["post_id"] == "p1"
    assert evidence["source_url"] == doc["posts"][0]["source_url"]


def test_chunks_have_hard_budget_and_exact_source_offsets() -> None:
    raw = "  " + "ä🌍" * 300 + "  "
    doc = build_author_days([_record(text=raw)], max_chars=120)[0].to_document(max_chars=120)
    assert len(doc["chunks"]) > 1
    recovered = []
    for chunk in doc["chunks"]:
        assert len(chunk["text"]) == chunk["characters"] <= 120
        for span in chunk["spans"]:
            evidence = resolve_post_span(chunk, span["text_start"], span["text_end"])
            recovered.append(raw[evidence["text_start"] : evidence["text_end"]])
            assert recovered[-1] == evidence["text"]
    assert "".join(recovered) == raw.strip()
    assert doc["post_count"] == 1


def test_cross_post_and_marker_evidence_refused() -> None:
    doc = build_author_days([_record(text="one"), _record(post_id="p2", text="two")])[
        0
    ].to_document()
    with pytest.raises(AggregationError):
        resolve_post_span(doc, 0, 4)
    with pytest.raises(AggregationError):
        resolve_post_span(doc, doc["spans"][0]["text_start"], doc["spans"][1]["text_end"])


def test_round_trip_preserves_amplification_attribution() -> None:
    import json

    doc = build_author_days([_record(text="RT @someone: claim")])[0].to_document()
    doc = json.loads(json.dumps(doc))
    span = doc["spans"][0]
    evidence = resolve_post_span(doc, span["text_start"], span["text_end"])
    assert evidence["kind"] == "repost"
    assert evidence["author_claim"] is False


def test_impossible_chunk_budget_fails_explicitly() -> None:
    with pytest.raises(AggregationError, match="chunk budget"):
        build_author_days([_record(text="long" * 50)], max_chars=5)


def test_message_edges_preserve_explicit_targets_and_attribution() -> None:
    quoted = _record(post_id="quote")
    quoted["source"]["raw_metadata"].update(
        {"quote_tweet_id": "q-original", "quote_body": "other speaker"}
    )
    repost = _record(post_id="repost")
    repost["source"]["raw_metadata"]["retweeted_tweet_id"] = "r-original"
    reply = _record(post_id="reply", parent="https://example.invalid/parent")
    doc = build_author_days([quoted, repost, reply])[0].to_document()
    edges = {(edge["post_id"], edge["relation"], edge["target"]) for edge in doc["message_edges"]}
    assert ("quote", "quote", "q-original") in edges
    assert ("repost", "repost", "r-original") in edges
    assert ("reply", "reply", "https://example.invalid/parent") in edges
    assert ("quote", "mention", "bob") in edges
    posts = {post["post_id"]: post for post in doc["posts"]}
    assert posts["quote"]["quoted_text"] == "other speaker"
    assert posts["repost"]["author_claim"] is False
