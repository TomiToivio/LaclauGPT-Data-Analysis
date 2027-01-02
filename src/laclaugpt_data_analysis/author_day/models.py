"""Author-day data model: constants, post fragments, the composed author-day and revision decisions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

BUILDER_VERSION = "1.3"

#: Platforms whose records are short messages and therefore eligible. Long documents are untouched
#: by this module, which is the point: the issue scopes the change to short-message services.
SHORT_MESSAGE_PLATFORMS = frozenset({"x", "twitter", "bluesky", "mastodon"})

#: Marker used to keep post boundaries inside the composed text. It is deliberately ugly so it
#: cannot be confused with discourse content, and it carries the post id that the evidence cites.
POST_DELIMITER = "\n\n<<post id={post_id} url={url}>>\n"

#: Repost markers per platform. Anything not matched here stays `original`, because guessing that a
#: post amplifies someone else would put words in the author's mouth.
REPOST_MARKERS = ("rt @", "rt:", "reposted", "boost")

#: Where a stable platform account identity may live, most authoritative first. ACDT imports store it
#: as ``actor_id``; the other names are the ones the collectors and earlier integrations use.
NATIVE_ACCOUNT_ID_KEYS = ("actor_id", "author_id", "user_id", "account_id")


class AggregationError(ValueError):
    """A record cannot be placed in an author-day without inventing something."""


@dataclass(frozen=True, slots=True)
class PostFragment:
    """One post inside an author-day, with everything needed to cite it."""

    post_id: str
    source_url: str
    created_at: str
    text: str
    language: str = ""
    kind: str = "original"
    parent_url: str = ""
    quoted_text: str = ""
    quote_id: str = ""
    repost_id: str = ""
    reply_id: str = ""
    thread_id: str = ""
    mentions: tuple[str, ...] = ()
    hashtags: tuple[str, ...] = ()
    collected_at: str = ""
    handoff_status: str = ""

    @property
    def is_author_claim(self) -> bool:
        """False for a pure repost: the words belong to whoever wrote them."""
        return self.kind != "repost"

    def to_dict(self) -> dict[str, Any]:
        return {
            "post_id": self.post_id,
            "source_url": self.source_url,
            "created_at": self.created_at,
            "text": self.text,
            "language": self.language,
            "kind": self.kind,
            "parent_url": self.parent_url,
            "quoted_text": self.quoted_text,
            "quote_id": self.quote_id,
            "repost_id": self.repost_id,
            "reply_id": self.reply_id,
            "thread_id": self.thread_id,
            "mentions": list(self.mentions),
            "hashtags": list(self.hashtags),
            "collected_at": self.collected_at,
            "handoff_status": self.handoff_status,
            "author_claim": self.is_author_claim,
        }


@dataclass(slots=True)
class AuthorDay:
    """One logical document: an account's day, its posts, and what the analysis may cite."""

    document_id: str
    project_id: str
    platform: str
    account_id: str
    day: str
    timezone: str
    posts: list[PostFragment] = field(default_factory=list)
    display_name: str = ""
    arena: str = ""
    identity_basis: str = "handle"
    content_hash: str = ""
    chunks: list[dict[str, Any]] = field(default_factory=list)

    def _parts(self) -> list[tuple[PostFragment, int, int]]:
        parts = []
        for post in self.posts:
            start = len(post.text) - len(post.text.lstrip())
            end = len(post.text.rstrip())
            if start < end:
                parts.append((post, start, end))
        return parts

    def _render(
        self, parts: Sequence[tuple[PostFragment, int, int]]
    ) -> tuple[str, list[dict[str, Any]]]:
        text = ""
        spans = []
        for post, source_start, source_end in parts:
            marker = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            if not text:
                marker = marker.lstrip()
            start = len(text) + len(marker)
            body = post.text[source_start:source_end]
            text += marker + body
            spans.append(
                {
                    "post_id": post.post_id,
                    "source_url": post.source_url,
                    "start": start,
                    "end": start + len(body),
                    "text_start": start,
                    "text_end": start + len(body),
                    "source_start": source_start,
                    "source_end": source_end,
                    "length": len(body),
                    "kind": post.kind,
                    "author_claim": post.is_author_claim,
                }
            )
        return text, spans

    def composed(self) -> tuple[str, list[dict[str, Any]]]:
        """Render the whole day with exact original-post character offsets."""
        return self._render(self._parts())

    def compose_text(self, *, max_chars: int = 12_000) -> str:
        """The analysis input: the day's posts in order, boundaries marked, nothing merged."""
        # A chunked day stays one logical document: the caller sends each chunk to a job but the document id and
        # the post ids are unchanged, so nothing is double counted.
        return self.composed()[0]

    def text_of(self, post_id: str) -> str:
        """The exact text an evidence span would cite for one post."""
        text, spans = self.composed()
        for span in spans:
            if span["post_id"] == post_id:
                return text[span["start"] : span["end"]]
        raise KeyError(f"no post {post_id!r} in {self.document_id}")

    def chunks_for(self, *, max_chars: int = 12_000) -> list[dict[str, Any]]:
        if max_chars <= 0:
            return []
        parts = self._parts()
        if len(self._render(parts)[0]) <= max_chars:
            return []
        chunks: list[dict[str, Any]] = []
        current: list[tuple[PostFragment, int, int]] = []
        size = 0
        for post, start, end in parts:
            marker = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            # Prefer whole posts; only split a post that cannot fit on its own.
            if current and size + len(marker) + end - start > max_chars:
                chunks.append(self._chunk(len(chunks), current))
                current, size = [], 0
            while start < end:
                overhead = len(marker if current else marker.lstrip())
                available = max_chars - size - overhead
                if available <= 0:
                    raise AggregationError("chunk budget cannot fit a post boundary")
                stop = min(end, start + available)
                current.append((post, start, stop))
                size += overhead + stop - start
                start = stop
                if start < end:
                    chunks.append(self._chunk(len(chunks), current))
                    current, size = [], 0
        if current:
            chunks.append(self._chunk(len(chunks), current))
        return chunks

    def _chunk(self, index: int, parts: Sequence[tuple[PostFragment, int, int]]) -> dict[str, Any]:
        text, spans = self._render(parts)
        return {
            "chunk_id": f"{self.document_id}#c{index}",
            "post_ids": list(dict.fromkeys(post.post_id for post, _, _ in parts)),
            "characters": len(text),
            "text": text,
            "spans": spans,
        }

    def to_document(self, *, max_chars: int = 12_000) -> dict[str, Any]:
        if not self.posts:
            raise AggregationError("an author-day with no posts is not a document")
        chunks = self.chunks_for(max_chars=max_chars)
        text, spans = self.composed()
        return {
            "id": self.document_id,
            "kind": "author_day",
            "schema_version": "1.2.0",  # #594: one span key ("spans"); the 1.1.0 aliases are gone
            "builder_version": BUILDER_VERSION,
            "project_id": self.project_id,
            "platform": self.platform,
            "account_id": self.account_id,
            "identity_basis": self.identity_basis,
            "display_name": self.display_name,
            "arena": self.arena,
            "day": self.day,
            "timezone": self.timezone,
            "post_count": len(self.posts),
            "own_post_count": sum(1 for post in self.posts if post.is_author_claim),
            "amplification_count": sum(1 for post in self.posts if not post.is_author_claim),
            "characters": sum(len(post.text) for post in self.posts),
            "post_ids": [post.post_id for post in self.posts],
            "first_post_at": self.posts[0].created_at,
            "last_post_at": self.posts[-1].created_at,
            "content_hash": self.content_hash,
            "chunks": chunks,
            "text": text,
            "spans": spans,
            "posts": [post.to_dict() for post in self.posts],
            "eligibility": self.eligibility(),
            "message_edges": self.message_edges(),
        }

    def message_edges(self) -> list[dict[str, str]]:
        """Message-level observed relations, never aggregate-level ideological claims."""
        edges = []
        for post in self.posts:
            targets = [
                ("reply", post.parent_url or post.reply_id),
                ("quote", post.quote_id),
                ("repost", post.repost_id),
                *(("mention", mention) for mention in post.mentions),
            ]
            for relation, target in dict.fromkeys(targets):
                if target:
                    edges.append(
                        {
                            "post_id": post.post_id,
                            "source_url": post.source_url,
                            "platform": self.platform,
                            "relation": relation,
                            "target": target,
                        }
                    )
        return edges

    def eligibility(self) -> dict[str, Any]:
        """What the relevance gate concluded per post, aggregated without losing the citations.

        An author-day does not overrule the gate: it inherits eligibility from its posts, and the
        posts that carry it are named. A day where nothing passed stays ineligible — aggregation is
        not a route into the corpus for a message the gate refused.
        """
        eligible = [post.post_id for post in self.posts if post.handoff_status == "ready"]
        ineligible = [post.post_id for post in self.posts if post.handoff_status != "ready"]
        return {
            "posts_eligible": len(eligible),
            "posts_ineligible": len(ineligible),
            "aggregate_eligible": bool(eligible),
            "contributing_post_ids": eligible,
            "excluded_post_ids": ineligible,
            "rule": "an author-day is analysable when at least one of its posts passed the gate",
        }


#: A stored revision is readable only while it is the highest one for its document. These helpers make that a
#: property of the write rather than of whichever reader happens to sort first.


@dataclass(frozen=True, slots=True)
class RevisionDecision:
    """What to do with one document given what is already stored for it."""

    action: str
    version: int
    supersedes: str
    filter: dict[str, Any]
    reason: str

    @property
    def writes(self) -> bool:
        return self.action == "write"

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "version": self.version,
            "supersedes": self.supersedes,
            "filter": self.filter,
            "reason": self.reason,
        }
