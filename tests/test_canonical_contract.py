from datetime import UTC, datetime

import pytest

from laclaugpt_data_analysis.canonical import (
    CanonicalRecord,
    ContentSection,
    DiscourseObject,
    Evidence,
    RawCaptureSection,
    SourceSection,
    Transcript,
)
from laclaugpt_data_analysis.exporters import write_research_bundle
from laclaugpt_data_analysis.interchange import (
    from_collection_record,
    from_ep24_legacy,
    from_mongo_document,
    read_csv,
    read_jsonl,
    read_sqlite,
    record_from_json,
    record_to_flat_row,
    record_to_json,
    to_mongo_document,
    write_csv,
    write_jsonl,
    write_sqlite,
)
from laclaugpt_data_analysis.models import ClassificationResult, Provenance
from laclaugpt_data_analysis.schema_version import (
    UnsupportedSchemaVersion,
    normalize_schema_version,
)


def sample_record() -> CanonicalRecord:
    source_url = "https://example.invalid/post/42"
    record = CanonicalRecord(
        source_url=source_url,
        source_native_ids={"document_id": "42"},
        raw_capture=RawCaptureSection(
            ref="raw/synthetic/42.json",
            payload={"id": "42", "native": {"kept": True}},
            content_type="application/json",
        ),
        source=SourceSection(platform="synthetic", author="researcher", language="en"),
        provenance=[Provenance(method="synthetic", created_at=datetime(2026, 9, 15, tzinfo=UTC))],
    )
    record.content.text = "A synthetic political statement."
    record.content.transcripts = [
        Transcript(
            id="t1",
            text="Synthetic transcript",
            language="en",
            translated_text="Synthetic translation",
            provider="fake-asr",
        )
    ]
    record.evidence = [
        Evidence(evidence_id="e1", kind="text-span", source_url=source_url, quote="synthetic")
    ]
    record.analysis.status = "analyzed"
    record.analysis.summary = "Synthetic summary"
    record.analysis.classifications = [
        ClassificationResult(
            label="example",
            source_url=source_url,
            confidence=0.75,
            task="synthetic",
        )
    ]
    record.analysis.formations = [
        DiscourseObject(
            object_id="formation_1",
            label="synthetic formation",
            kind="formation",
            evidence_ids=["e1"],
        )
    ]
    record.analysis.uncertainty = ["Synthetic ambiguity"]
    record.review.status = "PROVISIONAL"
    return record


def assert_same_record(left: CanonicalRecord, right: CanonicalRecord) -> None:
    assert right.canonical_dict() == left.canonical_dict()
    assert right.source_url == left.source_url


def test_json_round_trip_preserves_identity_and_analysis() -> None:
    record = sample_record()
    assert_same_record(record, record_from_json(record_to_json(record)))
    assert record.intermediate.asr[0]["text"] == "Synthetic transcript"
    assert record.human_readable.summary == "Synthetic summary"


def test_csv_jsonl_and_sqlite_round_trip(tmp_path) -> None:
    record = sample_record()

    csv_path = tmp_path / "record.csv"
    write_csv(csv_path, [record])
    assert_same_record(record, read_csv(csv_path)[0])

    jsonl_path = tmp_path / "record.jsonl"
    write_jsonl(jsonl_path, [record])
    assert_same_record(record, read_jsonl(jsonl_path)[0])

    db_path = tmp_path / "record.sqlite3"
    write_sqlite(db_path, [record])
    assert_same_record(record, read_sqlite(db_path)[0])


def test_wide_projection_contains_old_and_new_researcher_fields() -> None:
    row = record_to_flat_row(sample_record())
    assert row["whisper_transcript"] == "Synthetic transcript"
    assert row["whisper_language"] == "en"
    assert row["whisper_translated"] == "Synthetic translation"
    assert row["summary_analysis"] == "Synthetic summary"
    assert row["raw_ref"] == "raw/synthetic/42.json"
    assert "human_readable_markdown" in row
    assert "intermediate" in row
    assert "analysis" in row


def test_research_bundle_keeps_machine_and_human_outputs_in_sync(tmp_path) -> None:
    record = sample_record()
    bundle = write_research_bundle([record], tmp_path, stem="synthetic")

    jsonl_path = bundle["jsonl"]
    csv_path = bundle["csv"]
    reports = bundle["reports"]
    assert jsonl_path.exists()
    assert csv_path.exists()
    assert len(reports) == 1
    assert reports[0].exists()

    csv_text = csv_path.read_text(encoding="utf-8")
    assert "whisper_transcript" in csv_text
    assert "frame_1" in csv_text
    assert "raw_ref" in csv_text
    assert "human_readable_markdown" in csv_text
    assert "Synthetic transcript" in csv_text
    assert "Synthetic summary" in reports[0].read_text(encoding="utf-8")


def test_mongo_like_document_round_trip_ignores_backend_id() -> None:
    record = sample_record()
    document = to_mongo_document(record)
    document["_id"] = "backend-only-id"
    assert_same_record(record, from_mongo_document(document))
    assert document["raw_capture"]["payload"]["native"]["kept"] is True


def test_collection_adapter_preserves_source_url_and_core_fields() -> None:
    incoming = {
        "schema_version": "1.0",
        "document_id": "abc",
        "platform": "synthetic",
        "author": "example",
        "author_fullname": "Example Person",
        "source_url": "https://example.invalid/item/abc",
        "text": "Collected text",
        "language": "en",
        "engagement": {"likes": 2},
        "raw_ref": "raw/synthetic/abc.json",
        "raw_payload": {"native": "payload"},
        "media_references": [
            {"kind": "image", "url": "https://example.invalid/media.jpg", "media_index": 0}
        ],
        "collection_provenance": {"collector": "synthetic-collector", "collector_version": "1"},
    }
    record = from_collection_record(incoming)
    assert record.source_url == incoming["source_url"]
    assert record.source_native_ids["document_id"] == "abc"
    assert record.source.platform == "synthetic"
    assert record.content.text == "Collected text"
    assert record.content.media_references[0].kind == "image"
    assert record.provenance[0].metadata["stage"] == "collection"
    assert record.raw_capture.payload == {"native": "payload"}


def test_content_language_inherits_a_known_source_language() -> None:
    """#816: the stored text is in the source language unless the record says it is a translation.

    Measured on the live corpus 2026-12-09: 25 188 records carry both fields and none of them
    disagree, so a blank ``content.language`` next to a known ``source.language`` is a dropped
    fact, not a missing one.
    """
    record = CanonicalRecord(
        source_url="https://example.invalid/post/816-language",
        source=SourceSection(platform="rss", language="fi"),
        content=ContentSection(text="Eduskunta käsitteli tekoälyä täysistunnossa."),
    )
    assert record.content.language == "fi"


def test_an_explicit_content_language_is_never_overwritten() -> None:
    record = CanonicalRecord(
        source_url="https://example.invalid/post/816-explicit",
        source=SourceSection(platform="web", language="fi"),
        content=ContentSection(
            text="A synthetic summary written in another language.", language="en"
        ),
    )
    assert record.content.language == "en"


def test_translated_content_does_not_inherit_the_source_language() -> None:
    """A translation is the one case where the two fields legitimately differ."""
    record = CanonicalRecord(
        source_url="https://example.invalid/post/816-translation",
        source=SourceSection(platform="rss", language="fi"),
        content=ContentSection(
            text="Synthetic English rendering", translated_text="Synthetic English rendering"
        ),
    )
    assert record.content.language is None


def test_an_unknown_source_language_stays_unknown() -> None:
    """Absence of evidence is not evidence of English: the TikTok/Instagram class stays blank."""
    record = CanonicalRecord(
        source_url="https://example.invalid/post/816-capture",
        source=SourceSection(platform="tiktok", language=""),
        content=ContentSection(text="Synthetic caption"),
    )
    assert record.content.language is None


def test_text_only_record_is_first_class() -> None:
    record = CanonicalRecord(source_url="file+sha256:synthetic", content={"text": "text only"})
    assert record.content.transcripts == []
    assert record.content.ocr == []
    assert record.content.frames == []


def test_legacy_ep24_numbered_fields_become_structured_and_remain_exportable() -> None:
    record = from_ep24_legacy(
        {
            "authorUniqueId": "fake-author",
            "videoId": "123",
            "videoDescription": "Synthetic EP24-style row",
            "whisper_transcript": "Synthetic speech",
            "whisper_language": "en",
            "ocr_1": "Synthetic poster",
            "frame_1": "A synthetic frame description",
            "summary_analysis": "Synthetic analysis",
            "formula_of_populism_analysis": "Synthetic populism analysis",
        }
    )
    assert record.source_url == "tiktok:fake-author:123"
    assert len(record.content.transcripts) == 1
    assert len(record.content.ocr) == 1
    assert len(record.content.frames) == 1
    assert record.intermediate.frame_analysis[0]["description"] == "A synthetic frame description"
    assert record.analysis.summary == "Synthetic analysis"
    assert record.legacy["formula_of_populism_analysis"] == "Synthetic populism analysis"
    row = record_to_flat_row(record)
    assert row["frame_1"] == "A synthetic frame description"
    assert row["ocr_1"] == "Synthetic poster"
    assert row["whisper_transcript"] == "Synthetic speech"


def test_schema_version_transition_is_explicit() -> None:
    payload = sample_record().canonical_dict()
    payload["schema_version"] = "1.0"
    payload.pop("raw_capture")
    payload.pop("intermediate")
    payload.pop("human_readable")
    migrated = normalize_schema_version(payload)
    assert migrated.schema_version == "1.2.0"
    assert "intermediate" in migrated.canonical_dict()
    assert "human_readable" in migrated.canonical_dict()


def test_schema_1_1_records_upgrade_additively() -> None:
    payload = sample_record().canonical_dict()
    payload["schema_version"] = "1.1.0"
    migrated = normalize_schema_version(payload)
    assert migrated.schema_version == "1.2.0"
    assert migrated.analysis.floating_signifiers == []
    assert migrated.analysis.equivalence_chains == []
    assert migrated.analysis.stances == []


def test_unknown_schema_version_is_rejected() -> None:
    payload = sample_record().canonical_dict()
    payload["schema_version"] = "99.0.0"
    with pytest.raises(UnsupportedSchemaVersion):
        normalize_schema_version(payload)
