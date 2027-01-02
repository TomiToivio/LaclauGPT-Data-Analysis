"""AUTHOR/DAY aggregation for short-message services in AI26 (issue #594).

A single post is often too thin to carry a Laclaudian reading, and running the whole pipeline on it
anyway wastes a job and produces a fragment. This package composes the *author-day*: everything one
account said on one calendar day, kept as separate communicative acts rather than welded into one
voice. The rules (raw posts are never replaced, grouping is by platform account id and declared
timezone day, post boundaries survive, commentary is distinguished from amplification, and the
document is versioned and content-addressed) live in the sibling modules: models, fragments,
aggregation and revisions. This package re-exports the surface the old single module exposed so
existing imports keep working.
"""

from __future__ import annotations

from .aggregation import (
    build_author_days,
    locate,
    summarise,
)
from .fragments import (
    _account_identity,
    _fragment,
    _kind_of,
    _platform_of,
    _text_of,
    content_hash,
    day_of,
    document_id_for,
    parse_timestamp,
)
from .models import (
    BUILDER_VERSION,
    NATIVE_ACCOUNT_ID_KEYS,
    POST_DELIMITER,
    REPOST_MARKERS,
    SHORT_MESSAGE_PLATFORMS,
    AggregationError,
    AuthorDay,
    PostFragment,
    RevisionDecision,
)
from .revisions import (
    current_revision,
    next_revision,
    readable_revisions,
    resolve_post_span,
)

__all__ = [
    "AggregationError",
    "AuthorDay",
    "BUILDER_VERSION",
    "NATIVE_ACCOUNT_ID_KEYS",
    "POST_DELIMITER",
    "PostFragment",
    "REPOST_MARKERS",
    "RevisionDecision",
    "SHORT_MESSAGE_PLATFORMS",
    "_account_identity",
    "_fragment",
    "_kind_of",
    "_platform_of",
    "_text_of",
    "build_author_days",
    "content_hash",
    "current_revision",
    "day_of",
    "document_id_for",
    "locate",
    "next_revision",
    "parse_timestamp",
    "readable_revisions",
    "resolve_post_span",
    "summarise",
]
