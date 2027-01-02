"""Parse short-message records into post fragments: timestamps, day boundaries, stable identity and content hashes."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from .models import NATIVE_ACCOUNT_ID_KEYS, REPOST_MARKERS, AggregationError, PostFragment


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
