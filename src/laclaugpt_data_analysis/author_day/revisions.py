"""Revision bookkeeping for stored author-day documents: next/current/readable revisions and span resolution."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .models import BUILDER_VERSION, AggregationError, RevisionDecision


def next_revision(
    document_id: str,
    existing: Mapping[str, Any] | None,
    content_hash: str,
    *,
    builder_version: str = BUILDER_VERSION,
) -> RevisionDecision:
    """Decide whether a rebuild is a no-op, an update, or a refusal.

    The compare-and-set filter carries the version *and* the content hash the writer believes it is replacing.
    Two workers that both read version 3 cannot both write version 4: the second update matches no document and
    has to re-read, which is the difference between a lost update and a retry.
    """
    if not document_id.strip():
        raise AggregationError("a revision needs a document id")
    if existing is None:
        return RevisionDecision(
            action="write",
            version=1,
            supersedes="",
            filter={"id": document_id},
            reason="first revision",
        )
    version = int(existing.get("version") or 0)
    stored_hash = str(existing.get("content_hash") or "")
    stored_builder = str(existing.get("builder_version") or "")
    if version <= 0:
        raise AggregationError(f"stored revision for {document_id} has no positive version")
    if stored_hash == content_hash and stored_builder == builder_version:
        return RevisionDecision(
            action="skip",
            version=version,
            supersedes=stored_hash,
            filter={"id": document_id},
            reason="unchanged content under the same builder version",
        )
    reason = (
        "builder version changed; the document is rebuilt under the new shape"
        if stored_hash == content_hash
        else "content changed; the new revision supersedes the stored one"
    )
    return RevisionDecision(
        action="write",
        version=version + 1,
        supersedes=stored_hash,
        filter={"id": document_id, "version": version, "content_hash": stored_hash},
        reason=reason,
    )


def current_revision(documents: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The revision a reader may use: the highest one, with a conflict reported rather than resolved.

    Revisions are written one at a time, so two documents sharing the highest version mean two writers disagreed
    about the same base. Picking one silently would hide a lost update; the pick is deterministic and says so.
    """
    if not documents:
        raise AggregationError("no revisions to choose from")
    highest = max(int(document.get("version") or 0) for document in documents)
    contenders = [
        document for document in documents if int(document.get("version") or 0) == highest
    ]
    contenders.sort(key=lambda document: str(document.get("content_hash") or ""))
    chosen = dict(contenders[0])
    chosen["conflict"] = len(contenders) > 1
    if chosen["conflict"]:
        chosen["conflict_hashes"] = sorted(
            str(document.get("content_hash") or "") for document in contenders
        )
    return chosen


def readable_revisions(documents: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Every stored revision, each marked with whether a later one makes it history."""
    highest = max((int(document.get("version") or 0) for document in documents), default=0)
    return [
        {**dict(document), "superseded": int(document.get("version") or 0) < highest}
        for document in sorted(documents, key=lambda document: -int(document.get("version") or 0))
    ]


def resolve_post_span(document: Mapping[str, Any], start: int, end: int) -> dict[str, Any]:
    """Map a half-open Unicode character range to exactly one original post."""
    if not 0 <= start < end <= len(document["text"]):
        raise AggregationError("invalid evidence range")
    for span in document.get("spans", []):
        if span["start"] <= start < end <= span["end"]:
            if "source_start" not in span:
                raise AggregationError("legacy span requires rebuild")
            offset = span["source_start"] - span["start"]
            return {
                "post_id": span["post_id"],
                "source_url": span["source_url"],
                "text_start": start + offset,
                "text_end": end + offset,
                "text": document["text"][start:end],
                "kind": span["kind"],
                "author_claim": span["author_claim"],
            }
    raise AggregationError("evidence crosses post boundary or includes a marker")
