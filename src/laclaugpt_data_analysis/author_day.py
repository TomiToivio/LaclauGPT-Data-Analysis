"""AUTHOR/DAY aggregation for short-message services in AI26 (issue #594).

A single post is often too thin to carry a Laclaudian reading, and running the whole pipeline on it
anyway wastes a job and produces a fragment. This module composes the *author-day*: everything one
account said on one calendar day, kept as separate communicative acts rather than welded into one
voice.

The rules that make that honest rather than convenient:

* the raw post records are never replaced — this is a derived Analysis input;
* grouping is by platform + the platform's own stable account id + calendar day, never by display
  name, and never across platforms;
* post boundaries survive: every post keeps its id, URL, timestamp and its own text span, so a
  quotation can point at one post and not at "the day";
* an author's own commentary is distinguished from text they merely quoted or reposted, because
  amplification is evidence about them but it is not their claim;
* the document is versioned and content-addressed, so a late arrival supersedes an older version
  instead of being double counted.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo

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

    def _parts(self) -> list[tuple[PostFragment, int, int, int, int]]:
        """Post-body ranges, local to the post and absolute in the composed document."""
        text = ""
        parts: list[tuple[PostFragment, int, int, int, int]] = []
        for post in self.posts:
            body = post.text.strip()
            if not body:
                continue
            header = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            global_start = len(text) + len(header)
            parts.append((post, 0, len(body), global_start, global_start + len(body)))
            text += header + body
        return parts

    def composed(self) -> tuple[str, list[dict[str, Any]]]:
        """The analysis input and where each post lives inside it.

        The offsets matter because an evidence span must be able to cite a character range in one post rather
        than the whole day: a quotation that points at "the day" is not attributable, and a reviewer cannot check
        it without re-reading everything the account wrote.
        """
        text = ""
        spans: list[dict[str, Any]] = []
        for post, local_start, local_end, global_start, global_end in self._parts():
            body = post.text
            header = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            text += header + body.strip()[local_start:local_end]
            leading = len(body) - len(body.lstrip())
            spans.append(
                {
                    "post_id": post.post_id,
                    "source_url": post.source_url,
                    "start": global_start,
                    "end": global_end,
                    "text_start": global_start,
                    "text_end": global_end,
                    "length": local_end - local_start,
                    "author_claim": post.is_author_claim,
                    "kind": post.kind,
                    "source_start": leading + local_start,
                    "source_end": leading + local_end,
                    "source_text": body,
                }
            )
        # `strip()` is applied to the whole composition, so every offset shifts by what it removed.
        stripped = text.strip()
        shift = len(text) - len(text.lstrip())
        adjusted = [
            {
                **span,
                "start": span["start"] - shift,
                "end": span["end"] - shift,
                "text_start": span["text_start"] - shift,
                "text_end": span["text_end"] - shift,
            }
            for span in spans
            if span["start"] - shift >= 0
        ]

    def composed(self) -> tuple[str, list[dict[str, Any]]]:
        """Render the full logical document with exact original-source offsets."""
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
        current: list[tuple[PostFragment, int, int, int, int]] = []
        size = 0
        for post, local_start, local_end, global_start, _global_end in parts:
            marker = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            # Prefer whole posts; only split a post that cannot fit on its own.
            if current and size + len(marker) + local_end - local_start > max_chars:
                chunks.append(self._chunk(len(chunks), current))
                current, size = [], 0
            while local_start < local_end:
                # Count the full marker, including its leading newlines: using lstrip() here
                # undercounts the chunk text and allows it to exceed the hard budget.
                overhead = len(marker)
                available = max_chars - size - overhead
                if available <= 0:
                    raise AggregationError("chunk budget cannot fit a post boundary")
                stop = min(local_end, local_start + available)
                current.append(
                    (
                        post,
                        local_start,
                        stop,
                        global_start + local_start,
                        global_start + stop,
                    )
                )
                size += overhead + stop - local_start
                local_start = stop
                if local_start < local_end:
                    chunks.append(self._chunk(len(chunks), current))
                    current, size = [], 0
        if current:
            chunks.append(self._chunk(len(chunks), current))
        return chunks

    def _chunk(
        self,
        index: int,
        parts: Sequence[tuple[PostFragment, int, int, int, int]],
    ) -> dict[str, Any]:
        text, spans = self._render(parts)
        whole_text = self._render(self._parts())[0]
        shift = len(whole_text) - len(whole_text.lstrip())
        adjusted = [
            {
                **span,
                "start": span["start"] - shift,
                "end": span["end"] - shift,
                "text_start": span["text_start"] - shift,
                "text_end": span["text_end"] - shift,
            }
            for span in spans
        ]
        start = min((span["start"] for span in adjusted), default=0)
        end = max((span["end"] for span in adjusted), default=start)
        return {
            "chunk_id": f"{self.document_id}#c{index}",
            "post_ids": list(dict.fromkeys(post.post_id for post, _, _, _, _ in parts)),
            "characters": len(text),
            "text": text,
            "spans": adjusted,
            "text_spans": adjusted,
            "start": start,
            "end": end,
        }

    def _render(
        self, parts: Sequence[tuple[PostFragment, int, int, int, int]]
    ) -> tuple[str, list[dict[str, Any]]]:
        text = ""
        spans: list[dict[str, Any]] = []
        for post, local_start, local_end, global_start, global_end in parts:
            body = post.text
            header = POST_DELIMITER.format(post_id=post.post_id, url=post.source_url)
            text += header + body.strip()[local_start:local_end]
            leading = len(body) - len(body.lstrip())
            spans.append(
                {
                    "post_id": post.post_id,
                    "source_url": post.source_url,
                    "start": global_start,
                    "end": global_end,
                    "text_start": global_start,
                    "text_end": global_end,
                    "length": local_end - local_start,
                    "author_claim": post.is_author_claim,
                    "kind": post.kind,
                    "source_start": leading + local_start,
                    "source_end": leading + local_end,
                    "source_text": body,
                }
            )
        return text, spans

    def to_document(self, *, max_chars: int = 12_000) -> dict[str, Any]:
        if not self.posts:
            raise AggregationError("an author-day with no posts is not a document")
        chunks = self.chunks_for(max_chars=max_chars)
        text, spans = self.composed()
        return {
            "id": self.document_id,
            "kind": "author_day",
            "schema_version": "1.1.0",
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
            "text_spans": spans,
            "spans": spans,
            "post_spans": spans,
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


def parse_timestamp(value: Any) -> datetime:
    """Parse the timestamps the collectors store: ISO with Z or offset, and real datetimes."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            moment = datetime.fromisoformat(text)
        except ValueError as exc:
            raise AggregationError(f"unparseable timestamp {value!r}") from exc
    else:
        raise AggregationError("record has no publication timestamp")
    if moment.tzinfo is None:
        # A naive timestamp from a collector is UTC by contract (the collectors normalise to UTC),
        # and pretending a local offset would move posts across day boundaries.
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def day_of(moment: datetime, timezone_name: str) -> date:
    # A timezone that is not resolvable is an error, not a silent UTC fallback: the day boundary is
    # an analytical choice and must be the one the study declared.
    return moment.astimezone(ZoneInfo(timezone_name)).date()


def _account_identity(record: Mapping[str, Any]) -> tuple[str, str]:
    """The account id to group by, and the basis it came from.

    A handle in ``source.author`` is a *display-level* identity: it changes when someone renames, and
    two accounts can share one. The platform's own numeric/opaque id is the stable thing to group by,
    so it is searched for first — collectors put it in ``source_native_ids`` (ACDT imports call it
    ``actor_id``) and, where they preserved it, in ``source.raw_metadata``. The handle is only the
    fallback, and the caller records which happened so a document never claims a stability it lacks.
    """
    source = record.get("source") or {}
    for container_name, container in (
        ("native", record.get("source_native_ids") or {}),
        ("metadata", source.get("raw_metadata") or {}),
    ):
        for key in NATIVE_ACCOUNT_ID_KEYS:
            value = str(container.get(key) or "").strip()
            if value:
                return value, f"{container_name}:{key}"
    handle = str(source.get("author") or "").strip()
    if not handle:
        raise AggregationError(
            "short-message record has no platform account id: grouping by display name would "
            "silently merge people"
        )
    return handle, "handle"


def _text_of(record: Mapping[str, Any]) -> str:
    content = record.get("content") or {}
    return str(content.get("text") or "")


def _platform_of(record: Mapping[str, Any]) -> str:
    source = record.get("source") or {}
    return str(source.get("platform") or "").strip().casefold()


def _kind_of(record: Mapping[str, Any], text: str) -> str:
    metadata = (record.get("source") or {}).get("raw_metadata") or {}
    declared = str(metadata.get("kind") or metadata.get("post_kind") or "").strip().casefold()
    if declared in {"original", "reply", "quote", "repost"}:
        return declared
    lowered = text.lstrip().casefold()
    if any(lowered.startswith(marker) for marker in REPOST_MARKERS):
        return "repost"
    if metadata.get("repost_id") or metadata.get("retweeted_tweet_id"):
        return "repost"
    if metadata.get("quote_id") or metadata.get("quote_tweet_id"):
        return "quote"
    if (
        (record.get("source") or {}).get("parent_source_url")
        or metadata.get("reply_id")
        or metadata.get("in_reply_to_status_id")
    ):
        return "reply"
    return "original"


def _fragment(record: Mapping[str, Any]) -> PostFragment:
    source = record.get("source") or {}
    native = record.get("source_native_ids") or {}
    metadata = source.get("raw_metadata") or {}
    post_id = str(
        native.get("document_id")
        or native.get("platform_post_id")
        or record.get("source_url")
        or ""
    ).strip()
    if not post_id:
        raise AggregationError("record has neither a native id nor a URL")
    text = _text_of(record)
    return PostFragment(
        post_id=post_id,
        source_url=str(record.get("source_url") or "").strip(),
        created_at=parse_timestamp(source.get("created_at")).isoformat(timespec="seconds"),
        text=text,
        language=str((record.get("content") or {}).get("language") or source.get("language") or ""),
        kind=_kind_of(record, text),
        parent_url=str(source.get("parent_source_url") or ""),
        quoted_text=str(metadata.get("quoted_text") or metadata.get("quote_body") or ""),
        quote_id=str(metadata.get("quote_id") or metadata.get("quote_tweet_id") or ""),
        repost_id=str(metadata.get("repost_id") or metadata.get("retweeted_tweet_id") or ""),
        reply_id=str(metadata.get("reply_id") or metadata.get("in_reply_to_status_id") or ""),
        thread_id=str(metadata.get("thread_id") or metadata.get("conversation_id") or ""),
        mentions=tuple(str(item) for item in (metadata.get("mentions") or [])),
        hashtags=tuple(str(item) for item in (metadata.get("hashtags") or [])),
        collected_at=str(source.get("collected_at") or ""),
        handoff_status=str((record.get("handoff") or {}).get("status") or ""),
    )


def content_hash(posts: Iterable[PostFragment]) -> str:
    """Stable over what the analysis would actually read, so a no-op rebuild is detectable."""
    payload = [
        {"id": post.post_id, "at": post.created_at, "kind": post.kind, "text": post.text}
        for post in posts
    ]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def document_id_for(
    *, project_id: str, platform: str, account_id: str, day: date, timezone_name: str = "UTC"
) -> str:
    """Deterministic, readable, and independent of insertion order.

    The timezone is part of the identity: two studies that cut the day differently must not collide
    on the same document id.
    """
    zone = "" if timezone_name == "UTC" else f"{timezone_name}@"
    return f"author-day:{project_id}:{platform}:{account_id}:{zone}{day.isoformat()}"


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


def locate(text_spans: Sequence[Mapping[str, Any]], offset: int) -> dict[str, Any] | None:
    """Resolve a character offset in the composed text to a post and an offset inside it.

    This is the whole point of the spans: a stage that returns "chars 812–874 support this claim" becomes
    a citation of one message's words rather than of the entire day. Returns ``None`` for an offset in a
    delimiter or outside the text, because those are not quotable content.
    """
    for span in text_spans:
        if span["start"] <= offset < span["end"]:
            return {
                "post_id": span["post_id"],
                "offset": span.get("post_start", 0) + offset - span["start"],
            }
    return None


def resolve_post_span(container: Mapping[str, Any], start: int, end: int) -> dict[str, Any]:
    """Resolve a document/chunk character range to one post's untrimmed source text.

    ``container`` is either a full author-day document or one of its chunks. Span offsets are
    absolute in the document, including for chunks, so a caller holding a chunk can still report
    the same evidence coordinates as the document. A range that crosses a post boundary or lands
    in a delimiter is refused: attributing it to the nearest post would manufacture a quotation.
    """
    if start < 0 or end <= start:
        raise AggregationError("evidence range must be a non-empty forward range")
    spans = (
        container.get("text_spans") or container.get("spans") or container.get("post_spans") or []
    )
    if not isinstance(spans, Sequence):
        raise AggregationError("container has no span map")
    selected = None
    for span in spans:
        if not isinstance(span, Mapping):
            continue
        span_start = int(span.get("start", span.get("text_start", -1)))
        span_end = int(span.get("end", span.get("text_end", -1)))
        if span_start <= start and end <= span_end:
            selected = span
            break
    if selected is None:
        raise AggregationError("evidence range is not inside one post")
    source_text = selected.get("source_text")
    if not isinstance(source_text, str):
        for post in container.get("posts") or []:
            if isinstance(post, Mapping) and post.get("post_id") == selected["post_id"]:
                source_text = post.get("text")
                break
    if not isinstance(source_text, str):
        raise AggregationError("cannot recover the original post text for this span")
    offset = start - int(selected.get("start", selected.get("text_start", 0)))
    source_start = int(selected.get("source_start", 0)) + offset
    source_end = source_start + (end - start)
    if source_end > len(source_text):
        raise AggregationError("evidence range exceeds the original post text")
    return {
        "post_id": str(selected["post_id"]),
        "source_url": str(selected.get("source_url") or ""),
        "text": source_text[source_start:source_end],
        "text_start": source_start,
        "text_end": source_end,
        "kind": str(selected.get("kind") or ""),
        "author_claim": bool(selected.get("author_claim", True)),
    }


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


def resolve_post_span(document_or_chunk: Mapping[str, Any], start: int, end: int) -> dict[str, Any]:
    """Resolve one evidence span; refuse markers, cross-post spans and legacy maps."""
    text = document_or_chunk["text"]
    if not 0 <= start < end <= len(text):
        raise AggregationError("invalid evidence offsets")
    for span in document_or_chunk.get("spans", []):
        if span["text_start"] <= start < end <= span["text_end"]:
            post_start = span["post_start"] + start - span["text_start"]
            return {
                "post_id": span["post_id"],
                "source_url": span["source_url"],
                "text_start": post_start,
                "text_end": post_start + end - start,
                "text": text[start:end],
                "kind": span["kind"],
                "author_claim": span["author_claim"],
            }
    raise AggregationError("evidence must lie inside one original post span")
