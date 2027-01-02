"""Turn stored record metadata into observed SNARelation inputs (explicit ties only)."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from ..knowledge_graph import (
    SNARelation,
)
from .inputs import (
    HANDLE,
    PROJECT_ID,
    RETWEET_PREFIX,
    StoredRelations,
    _digest,
    _mapping,
    _text,
    _timestamp,
)


def _actor_id(platform: str, handle: str) -> str:
    """A platform-scoped actor identity.

    The same handle on two platforms is two different actors, so the platform is part of the ID. A
    display label is never part of an identity, and no cross-platform merge is attempted.
    """
    return f"actor:{platform}:{handle.strip().casefold()}"


def relations_from_records(
    records: Iterable[Mapping[str, Any]], *, project_id: str = PROJECT_ID
) -> StoredRelations:
    """Read observed actor ties from record metadata.

    A tie exists only where a source explicitly addresses another actor: a structured ``mentions``
    entry, an addressed ``@handle`` in the text, or a retweet prefix. A stored ``parent_document_id``
    is *not* used as a reply edge: for X it is the conversation root of a reply (the immediate
    parent is not stored), and for web captures it is the post that linked to the page. Neither is
    a reply between the two authors, and writing one would invent a tie.
    """
    found = StoredRelations()
    observed = list(records)
    authors: dict[tuple[str, str], str] = {}
    for record in observed:
        source = _mapping(record.get("source"))
        platform = _text(source.get("platform"))
        author = _text(source.get("author")) or _text(source.get("author_fullname"))
        if platform and author:
            authors.setdefault((platform, author.casefold()), author)

    seen: set[str] = set()
    for record in observed:
        source = _mapping(record.get("source"))
        platform = _text(source.get("platform"))
        author = _text(source.get("author")) or _text(source.get("author_fullname"))
        source_url = _text(record.get("source_url"))
        if not (platform and author and source_url):
            if _text(_mapping(source.get("raw_metadata")).get("parent_document_id")):
                found.thread_pointers += 1
            continue
        if _text(_mapping(source.get("raw_metadata")).get("parent_document_id")):
            found.thread_pointers += 1
        own = author.casefold()
        text = _text(_mapping(record.get("content")).get("text"))
        retweeted = RETWEET_PREFIX.match(text)
        retweeted_handle = retweeted.group(1).casefold() if retweeted else ""
        structured = [
            handle
            for handle in _mapping(source.get("raw_metadata")).get("mentions") or []
            if isinstance(handle, str) and handle.strip()
        ]
        candidates = [(handle, "raw_metadata.mentions") for handle in structured]
        if not structured:
            candidates = [(match.group(1), "@handle") for match in HANDLE.finditer(text)]
        for handle, basis in candidates:
            key = handle.strip().casefold()
            if key == own:
                continue
            target = authors.get((platform, key))
            if not target:
                found.unresolved_handles += 1
                continue
            kind = "repost" if key == retweeted_handle else "mention"
            relation_id = f"sna:{kind}:{_digest(source_url, platform, key)}"
            if relation_id in seen:
                continue
            seen.add(relation_id)
            found.relations.append(
                SNARelation(
                    relation_id=relation_id,
                    source_actor_id=_actor_id(platform, author),
                    target_actor_id=_actor_id(platform, target),
                    relation_type=kind,
                    source_url=source_url,
                    timestamp=_timestamp(source.get("created_at")),
                    platform=platform,
                    weight=1.0,
                    evidence_ids=["evidence:" + _digest(source_url, kind, key)],
                    provenance_id="prov:" + _digest(source_url, relation_id),
                    properties={"evidence": basis, "handle": target, "project_id": project_id},
                )
            )
            if kind == "repost":
                found.reposts += 1
            elif basis == "raw_metadata.mentions":
                found.structured_mentions += 1
            else:
                found.text_mentions += 1
    if found.thread_pointers:
        found.notes.append(
            f"{found.thread_pointers} record(s) carry a parent_document_id; that field is a "
            "conversation root or discovery link, not an immediate reply target, so no reply tie "
            "was written for them."
        )
    if found.unresolved_handles:
        found.notes.append(
            f"{found.unresolved_handles} addressed handle(s) did not resolve to an author inside "
            "this corpus; no tie was written for them."
        )
    return found
