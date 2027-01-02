"""Build author-day documents from post fragments and resolve/locate text spans in them."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Mapping, Sequence

from .fragments import (
    _account_identity,
    _fragment,
    _platform_of,
    content_hash,
    day_of,
    document_id_for,
    parse_timestamp,
)
from .models import SHORT_MESSAGE_PLATFORMS, AggregationError, AuthorDay


def build_author_days(
    records: Iterable[Mapping[str, Any]],
    *,
    timezone_name: str = "UTC",
    max_chars: int = 12_000,
    min_posts: int = 1,
) -> list[AuthorDay]:
    """Group short-message records into author-days, newest post last inside each day."""
    groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for record in records:
        platform = _platform_of(record)
        if platform not in SHORT_MESSAGE_PLATFORMS:
            continue
        account_id, basis = _account_identity(record)
        moment = parse_timestamp((record.get("source") or {}).get("created_at"))
        day = day_of(moment, timezone_name)
        project_id = str(record.get("project_id") or "").strip()
        if not project_id:
            raise AggregationError("record has no project_id: datasets must stay isolated")
        key = (project_id, platform, account_id.casefold(), day.isoformat())
        group = groups.setdefault(
            key,
            {
                "project_id": project_id,
                "platform": platform,
                "variants": set(),
                "bases": set(),
                "day": day,
                "display_name": str((record.get("source") or {}).get("author_fullname") or ""),
                "arena": str(record.get("arena") or ""),
                "by_id": {},
            },
        )
        group["variants"].add(account_id)
        group["bases"].add(basis)
        fragment = _fragment(record)
        existing = group["by_id"].get(fragment.post_id)
        # Duplicate deliveries and edits collapse to one post. The later collection wins, because it
        # is the version the platform was serving most recently; the older one is not counted again.
        if existing is None or fragment.collected_at >= existing.collected_at:
            group["by_id"][fragment.post_id] = fragment

    documents: list[AuthorDay] = []
    for (project_id, platform, _account, day_text), group in sorted(groups.items()):
        posts = sorted(group["by_id"].values(), key=lambda post: (post.created_at, post.post_id))
        if len(posts) < min_posts:
            continue
        # Deterministic canonical spelling: one account written with different casing across records
        # must not yield an id that depends on which record happened to be read first.
        account_id = sorted(group["variants"])[0]
        basis = sorted(group["bases"])[0]
        document = AuthorDay(
            document_id=document_id_for(
                project_id=project_id,
                platform=platform,
                account_id=account_id,
                day=date.fromisoformat(day_text),
                timezone_name=timezone_name,
            ),
            project_id=project_id,
            platform=platform,
            account_id=account_id,
            day=day_text,
            timezone=timezone_name,
            posts=posts,
            display_name=group["display_name"],
            arena=group["arena"],
            identity_basis=basis,
            content_hash=content_hash(posts),
        )
        document.chunks = document.chunks_for(max_chars=max_chars)
        documents.append(document)
    return documents


def locate(spans: Sequence[Mapping[str, Any]], offset: int) -> dict[str, Any] | None:
    """Resolve a character offset in the composed text to a post and an offset inside it.

    This is the whole point of the spans: a stage that returns "chars 812–874 support this claim" becomes
    a citation of one message's words rather than of the entire day. Returns ``None`` for an offset in a
    delimiter or outside the text, because those are not quotable content.
    """
    for span in spans:
        if span["start"] <= offset < span["end"]:
            return {
                "post_id": span["post_id"],
                "offset": span.get("source_start", span.get("post_start", 0))
                + offset
                - span["start"],
            }
    return None


def summarise(documents: Sequence[AuthorDay]) -> dict[str, Any]:
    """The pilot's comparison numbers, counted from the documents rather than estimated."""
    posts = sum(len(document.posts) for document in documents)
    return {
        "author_days": len(documents),
        "posts": posts,
        "own_posts": sum(1 for doc in documents for post in doc.posts if post.is_author_claim),
        "amplification_posts": sum(
            1 for doc in documents for post in doc.posts if not post.is_author_claim
        ),
        "chunks": sum(len(doc.chunks) for doc in documents),
        "characters": sum(len(post.text) for doc in documents for post in doc.posts),
        "platforms": sorted({doc.platform for doc in documents}),
        "singleton_days": sum(1 for doc in documents if len(doc.posts) == 1),
    }
