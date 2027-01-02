"""Small boundary helpers for Finnish Parliament speech records (#635)."""

from __future__ import annotations

from typing import Any, Mapping

from .canonical import CanonicalRecord


def is_parliamentary_speech(source: Mapping[str, Any]) -> bool:
    return str(source.get("source_type") or "").casefold() == "parliamentary_speech"


def speaker_id(record: CanonicalRecord) -> str:
    """Prefer the collector's stable Eduskunta identity, never an inferred name."""
    raw = record.source.raw_metadata
    return _person_id(record.source_native_ids, raw)


def _person_id(native: Mapping[str, Any], raw: Mapping[str, Any]) -> str:
    values = set()
    for value in (native.get("person_id"), raw.get("speaker_id")):
        if value is None or value == "":
            continue
        person = str(value).strip()
        if person.casefold().startswith("fi-eduskunta:"):
            person = person.split(":", 1)[1]
        if not person.isdigit():
            return ""
        values.add(person)
    return f"FI-Eduskunta:{next(iter(values))}" if len(values) == 1 else ""


def parliamentary_context(record: CanonicalRecord) -> dict[str, Any]:
    """Institutional context is not evidence of agreement or an explicit reply."""
    raw = record.source.raw_metadata
    return {
        "speech_id": record.source_native_ids.get("speech_id")
        or record.source_native_ids.get("document_id")
        or raw.get("speech_id"),
        "speaker_id": speaker_id(record),
        "speaker_name": record.source.author or record.source.author_fullname,
        "speaker_role": raw.get("speaker_role"),
        "parliamentary_group": raw.get("parliamentary_group"),
        "party_candidate": raw.get("party_candidate") or raw.get("party_name_en"),
        "party_attribution": "unverified speech-time descriptor",
        "speech_time": record.source.created_at.isoformat() if record.source.created_at else None,
        "matter": raw.get("matter"),
        "agenda": raw.get("agenda"),
        "chair_utterance": raw.get("chair_utterance") or raw.get("chair_procedural_turn"),
        "keyword_matched_context": raw.get("keyword_matched_context")
        or raw.get("keyword_matched_neighbours"),
    }


def eligible_statement(record: Mapping[str, Any], statement: Mapping[str, Any]) -> bool:
    """Fail closed for parliamentary network exports, including older stored runs."""
    source = record.get("source") or {}
    if not is_parliamentary_speech(source):
        return True
    metadata = statement.get("metadata") or {}
    evidence = statement.get("evidence") or {}
    text = (record.get("content") or {}).get("text") or ""
    start, end = evidence.get("start_char"), evidence.get("end_char")
    person = str((metadata.get("parliamentary_speech") or {}).get("speaker_id") or "")
    raw = source.get("raw_metadata") or {}
    actual = _person_id(record.get("source_native_ids") or {}, raw)
    return bool(
        actual
        and person == actual == statement.get("actor_id")
        and metadata.get("attribution") == "own"
        and not statement.get("abstained")
        and statement.get("agreement") is not None
        and evidence.get("exact") is True
        and isinstance(start, int)
        and isinstance(end, int)
        and 0 <= start < end <= len(text)
        and text[start:end] == evidence.get("quote")
    )
