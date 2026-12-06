"""Source-record boundary compatibility (#726).

The audit in #730 fixed the write path and the #426 test pinned undeclared
``source`` keys. The boundary the parent contract still asks to test explicitly
is narrower: what a *collected source* means when it crosses the handoff and a
stage write, and what must never be inferred, merged or overwritten on the way.

These tests use synthetic rows only. They pin four rules:

1. the canonical identity and its locators survive the handoff unchanged;
2. verbatim source text stays distinct from Stage 1-derived observations;
3. absent optional metadata is left absent — never fabricated;
4. a stage-scoped write preserves the original source, earlier analysis and
   sibling stage outputs.
"""

from __future__ import annotations

from typing import Any

from laclaugpt_data_analysis.distributed_worker import MongoCollectionHandoff
from laclaugpt_data_analysis.storage import MongoStore


class _OneRow:
    def __init__(self, row: dict[str, Any]) -> None:
        self.row = row

    def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        assert query == {"project_id": "ai26", "source_url": self.row["source_url"]}
        return self.row


def _handoff(row: dict[str, Any]) -> MongoCollectionHandoff:
    handoff = object.__new__(MongoCollectionHandoff)
    handoff.collection = _OneRow(row)
    handoff.project_id = "ai26"
    return handoff


class _RecordingCollection:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []

    def update_one(self, identity: dict[str, Any], update: dict[str, Any], upsert: bool) -> None:
        self.updates.append(update["$set"])


def _store() -> tuple[MongoStore, _RecordingCollection]:
    collection = _RecordingCollection()
    store = MongoStore.__new__(MongoStore)
    store.collection = collection
    store.project_id = "ai26"
    return store, collection


def test_resolve_preserves_identity_and_source_locators() -> None:
    row = {
        "project_id": "ai26",
        "schema_version": "1.2.0",
        "source_url": "https://example.org/post/1?a=1&b=2",
        "source_native_ids": {"tiktok": "123"},
        "source": {
            "platform": "tiktok",
            "language": "fi",
            "country": "FI",
            "locations": [{"name": "Helsinki", "country": "FI", "source_field": "geo"}],
            "raw_ref": "allas://synthetic-bucket/raw.json",
        },
        "content": {"text": "Verbatim caption.\nSecond line.", "title": "Title"},
    }

    record = _handoff(row).resolve(row["source_url"])

    assert record.source_url == "https://example.org/post/1?a=1&b=2"
    assert record.source_native_ids == {"tiktok": "123"}
    assert record.source.locations[0].name == "Helsinki"
    assert record.source.locations[0].source_field == "geo"
    assert record.source.raw_ref == "allas://synthetic-bucket/raw.json"
    assert record.content.text == "Verbatim caption.\nSecond line."


def test_verbatim_text_is_not_replaced_by_stage1_observations() -> None:
    """``content.text`` is what the source said; transcripts/OCR are derived."""
    row = {
        "project_id": "ai26",
        "schema_version": "1.2.0",
        "source_url": "https://example.org/video",
        "content": {
            "text": "Verbatim caption.",
            "transcripts": [{"id": "t1", "text": "Derived ASR transcript."}],
            "ocr": [{"id": "o1", "text": "Derived OCR text."}],
        },
    }

    record = _handoff(row).resolve(row["source_url"])

    assert record.content.text == "Verbatim caption."
    assert record.content.transcripts[0].text == "Derived ASR transcript."
    assert record.content.ocr[0].text == "Derived OCR text."
    # The derived layers are stored beside the verbatim text, never folded into it.
    assert record.canonical_dict()["content"]["text"] == "Verbatim caption."


def test_absent_optional_metadata_is_not_invented() -> None:
    row = {
        "project_id": "ai26",
        "schema_version": "1.2.0",
        "source_url": "https://example.org/minimal",
        "source": {"platform": "rss"},
    }

    record = _handoff(row).resolve(row["source_url"])

    assert record.source.platform == "rss"
    assert record.source.created_at is None
    assert record.source.country == ""
    assert record.source.language == ""
    assert record.source.locations == []
    assert record.content.text == ""
    assert record.content.transcripts == []
    assert record.source.extensions == {}
    # No fabricated native id, URL substitution or collection timestamp.
    assert record.source_native_ids == {}


def test_malformed_optional_timestamp_degrades_instead_of_failing() -> None:
    row = {
        "project_id": "ai26",
        "schema_version": "1.2.0",
        "source_url": "https://example.org/feed-item",
        "source": {"created_at": "not a real date", "raw_metadata": {"feed": "synthetic"}},
    }

    record = _handoff(row).resolve(row["source_url"])

    assert record.source.created_at is None
    assert record.source.raw_metadata == {"feed": "synthetic"}


def test_stage_write_targets_only_its_own_stage_output() -> None:
    row = {
        "source_url": "https://example.org/staged",
        "intermediate": {"stage_outputs": {"summary": ["text"]}},
    }
    store, collection = _store()

    store.write([row])

    assert collection.updates == [
        {
            "project_id": "ai26",
            "source_url": "https://example.org/staged",
            "intermediate.stage_outputs.summary": ["text"],
        }
    ]
    # Neither the source document, its content nor an existing analysis is in the $set.
    # ``source_url`` is the identity key, not the source document.
    assert not any(
        key.startswith(("content", "analysis", "review"))
        or key == "source"
        or key.startswith("source.")
        for key in collection.updates[0]
    )


def test_stage_write_cannot_erase_source_or_previous_analysis() -> None:
    """Apply the produced ``$set`` to an existing document and check what survives."""
    existing = {
        "project_id": "ai26",
        "source_url": "https://example.org/staged",
        "source": {"platform": "tiktok", "extensions": {"backfill": "#295"}},
        "content": {"text": "Verbatim caption."},
        "analysis": {"status": "complete", "summary": "Earlier analysis."},
        "intermediate": {"stage_outputs": {"frames": ["older frame output"]}},
    }
    row = {
        "source_url": "https://example.org/staged",
        "intermediate": {"stage_outputs": {"summary": ["new summary"]}},
    }
    store, collection = _store()

    store.write([row])
    for path, value in collection.updates[0].items():
        if path == "project_id":
            existing["project_id"] = value
        elif path == "source_url":
            existing["source_url"] = value
        elif path.startswith("intermediate.stage_outputs."):
            stage = path.removeprefix("intermediate.stage_outputs.")
            existing["intermediate"]["stage_outputs"][stage] = value

    assert existing["source"] == {"platform": "tiktok", "extensions": {"backfill": "#295"}}
    assert existing["content"] == {"text": "Verbatim caption."}
    assert existing["analysis"] == {"status": "complete", "summary": "Earlier analysis."}
    assert existing["intermediate"]["stage_outputs"] == {
        "frames": ["older frame output"],
        "summary": ["new summary"],
    }
