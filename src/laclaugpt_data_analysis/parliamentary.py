"""Read an Eduskunta speech without inventing what it does not say (#635).

The Collection half of this contract landed as `eduskunta.to_record` (#562) and, measured against the
wording of #635, the two do not use the same names:

===================  ===================================  ==========================
#635 says            the collector emits                 consequence here
===================  ===================================  ==========================
``source_type``      ``"speech"``                         matched by both, so no
                     (contract: ``parliamentary_speech``) record is silently skipped
``source_native_ids`` ``raw_metadata.speech_id``           read from either place
``.speech_id``                                             and recorded as
``.person_id``       ``raw_metadata.speaker_person_id``    ``identity_basis``
``party_candidate``  ``party`` / ``party_code`` /          exposed as an unverified
                     ``group_id`` / ``group_name``         descriptor, never as a
                                                           verified affiliation
``chair_utterance``  ``raw_metadata.chair.text``           kept apart from the
                                                           speaker's words
===================  ===================================  ==========================

No parliamentary record exists in the store yet, so nothing is broken by the drift — but a reader that
matched only one vocabulary would ingest nothing at all, and would fail silently. This module accepts both
and says which basis it used.

What it refuses to do is as important as what it does. A parliamentary transcript is the easiest place in
this corpus to manufacture a discourse network out of procedure: two speeches can share a party, a matter,
an agenda item and a minute without either speaker addressing the other. Nothing here infers a stance or a
response edge from party, group, co-mention, adjacency or the chair's procedural turn. Only a reference the
record itself carries becomes a relation.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

#: Both spellings name the same thing. A reader that accepts one and not the other fails silently.
SPEECH_SOURCE_TYPES = frozenset({"parliamentary_speech", "speech"})
PARLIAMENTARY_PLATFORMS = frozenset({"eduskunta"})


class ParliamentaryRecordError(ValueError):
    """A record that claims to be a speech but cannot be cited as one."""


@dataclass(frozen=True)
class SpeechView:
    """One speech as the analysis may cite it.

    ``text`` is the original Finnish text and nothing else: the translation is a pipeline artefact and the
    chair's utterance belongs to the chair, so neither may become the text a quotation is drawn from.
    """

    record_id: str
    speech_id: str
    person_id: str
    identity_basis: str
    speaker_name: str
    speaker_role: str
    party_descriptor: str
    party_is_verified: bool
    parliamentary_group: str
    matter: Mapping[str, Any] = field(default_factory=dict)
    agenda: Mapping[str, Any] = field(default_factory=dict)
    chair_text: str = ""
    keyword_matched_context: str = ""
    text: str = ""
    language: str = "fi"
    translated_text: str = ""
    translation_is_evidence: bool = False
    started_at: str = ""
    source_url: str = ""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def is_parliamentary_speech(record: Mapping[str, Any]) -> bool:
    """True for an Eduskunta speech in either vocabulary."""
    source = _mapping(record.get("source"))
    platform = _text(source.get("platform")).casefold()
    source_type = _text(source.get("source_type")).casefold()
    return platform in PARLIAMENTARY_PLATFORMS or source_type in SPEECH_SOURCE_TYPES


def _identity(record: Mapping[str, Any], metadata: Mapping[str, Any]) -> tuple[str, str, str]:
    """Speech and person ids, and where they were found.

    The contract puts them in ``source_native_ids``; the shipped collector puts them in
    ``raw_metadata``. Reading only one of those is how a backfill reports zero rows and nobody notices.
    """
    native = _mapping(record.get("source_native_ids"))
    speech_id = _text(native.get("speech_id")) or _text(metadata.get("speech_id"))
    person_id = (
        _text(native.get("person_id"))
        or _text(metadata.get("speaker_person_id"))
        or _text(metadata.get("speaker_id"))
        or _text(_mapping(record.get("source")).get("author_id"))
    )
    if _text(native.get("speech_id")):
        basis = "native:source_native_ids"
    elif _text(metadata.get("speech_id")):
        basis = "metadata:raw_metadata"
    else:
        basis = ""
    return speech_id, person_id, basis


def _speech_id_from_url(source_url: str) -> str:
    """``eduskunta:PUH 99/2025/5/1/3`` carries the official speech number."""
    prefix = "eduskunta:"
    return source_url[len(prefix) :].strip() if source_url.startswith(prefix) else ""


def speech_view(record: Mapping[str, Any]) -> SpeechView:
    """Normalise one parliamentary record, whichever vocabulary it arrives in."""
    if not is_parliamentary_speech(record):
        raise ParliamentaryRecordError("record is not an Eduskunta speech")

    source = _mapping(record.get("source"))
    content = _mapping(record.get("content"))
    metadata = _mapping(source.get("raw_metadata"))

    source_url = _text(record.get("source_url"))
    speech_id, person_id, basis = _identity(record, metadata)
    if not speech_id:
        from_url = _speech_id_from_url(source_url)
        if from_url:
            speech_id = from_url
            basis = "uri:source_url"
    if not speech_id:
        raise ParliamentaryRecordError("a speech without a speech id cannot be cited")
    if not basis:
        basis = "uri:source_url" if source_url else ""

    text = _text(content.get("text"))
    if not text:
        raise ParliamentaryRecordError(f"speech {speech_id} has no original text")

    chair = _mapping(metadata.get("chair"))
    record_id = (
        _text(record.get("id"))
        or hashlib.sha256(f"{speech_id}|{person_id}".encode()).hexdigest()[:24]
    )

    return SpeechView(
        record_id=record_id,
        speech_id=speech_id,
        person_id=person_id,
        identity_basis=basis,
        speaker_name=_text(source.get("author")) or _text(metadata.get("speaker_name")),
        speaker_role=_text(metadata.get("speaker_role")),
        # The party printed beside a speech is a page descriptor. It is not a verified affiliation and it
        # must not become the actor's identity or an edge to everyone else who shares it.
        party_descriptor=_text(metadata.get("party_candidate")) or _text(metadata.get("party")),
        party_is_verified=False,
        parliamentary_group=_text(metadata.get("parliamentary_group"))
        or _text(metadata.get("group_name")),
        matter=dict(_mapping(metadata.get("matter"))),
        agenda=dict(_mapping(metadata.get("agenda"))),
        chair_text=_text(metadata.get("chair_utterance")) or _text(chair.get("text")),
        keyword_matched_context=_text(metadata.get("keyword_matched_context")),
        text=text,
        language=_text(content.get("language")) or _text(source.get("language")) or "fi",
        translated_text=_text(content.get("translated_text")),
        # A translation is produced by this pipeline. Quoting it is quoting ourselves.
        translation_is_evidence=False,
        started_at=_text(source.get("created_at")),
        source_url=source_url,
    )


def quote(view: SpeechView, start: int, end: int) -> dict[str, Any]:
    """An evidence span in the **original Finnish** text, with the quote it covers."""
    if not 0 <= start < end <= len(view.text):
        raise ParliamentaryRecordError(f"span {start}:{end} is outside the speech text")
    return {
        "speech_id": view.speech_id,
        "person_id": view.person_id,
        "source_url": view.source_url,
        "quote": view.text[start:end],
        "start_char": start,
        "end_char": end,
        "language": view.language,
    }


def relation_candidates(views: Iterable[SpeechView]) -> list[dict[str, Any]]:
    """Edges the records themselves justify — which, for parliamentary speeches, is none.

    Deliberately empty. The tempting edges here are all procedural artefacts:

    * **party** — two speakers share a party; that is not an address, an agreement or a stance;
    * **group / parliamentary_group** — same, one level further from the speaker;
    * **co-mention** — both names appear in a keyword-matched page;
    * **adjacency** — consecutive speeches in a debate are frequently the chair and an unrelated member;
    * **chair turns** — procedure, not argument.

    A stance or response edge needs a reference the speaker made. When the collector carries such a
    reference it belongs in the record first; until then this returns nothing rather than guessing.
    """
    list(views)  # consumed for symmetry with the other builders; no edge is derived from it
    return []


def distinct_speeches(views: Iterable[SpeechView]) -> list[SpeechView]:
    """Collapse revisions and translated variants of the same speech to one.

    Identity is the official speech number. A re-collected or amended record replaces the earlier one, and a
    translated variant is the same speech, not a second intervention by the same person — counting it twice
    would inflate that speaker's contribution.
    """
    chosen: dict[str, SpeechView] = {}
    for view in views:
        current = chosen.get(view.speech_id)
        if current is None or view.started_at >= current.started_at:
            chosen[view.speech_id] = view
    return sorted(chosen.values(), key=lambda view: (view.started_at, view.speech_id))
