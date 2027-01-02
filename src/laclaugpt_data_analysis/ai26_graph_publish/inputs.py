"""Typed network inputs for AI26 publication and the small helpers that coerce stored values."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Mapping

from ..canonical import ReviewStatus
from ..interoperability import DiscourseStatement
from ..knowledge_graph import (
    SNARelation,
)

PROJECT_ID = "ai26"

#: An explicitly addressed handle in the text. Deliberately narrow: a bare name that happens to
#: equal an author is not a mention, and treating it as one would manufacture ties from labels.
HANDLE = re.compile(r"(?<![\w@])@([A-Za-z0-9_.-]{2,64})")

#: The X collector rewrites a retweet body as ``RT @handle: text``. That address is a repost rather
#: than a mention, so the graph records the distinction instead of flattening both into one type.
RETWEET_PREFIX = re.compile(r"\s*RT @([A-Za-z0-9_.-]{2,64}):")

#: A DNA statement needs an explicit qualifier, evidence and provenance reference. The values below
#: are the recorded ones; ``unknown`` stance is published as recorded and counted, never upgraded.
_STANCE_UNKNOWN = "unknown"


def _digest(*parts: object) -> str:
    payload = "\x1f".join(str(part) for part in parts).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:24]


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _rows(value: Any) -> list[Mapping[str, Any]]:
    return [row for row in value if isinstance(row, Mapping)] if isinstance(value, list) else []


def _timestamp(value: Any) -> datetime | None:
    """Parse a stored ISO timestamp without inventing one when it is missing."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    text = _text(value)
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _confidence(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0.0 <= number <= 1.0 else None


def _review_status(validation_status: str) -> ReviewStatus:
    """Map a stored validation label onto the canonical review vocabulary.

    ``needs_review`` is still provisional: the coder asked for a human decision, so nothing here
    promotes it. Only an explicit acceptance in the stored record could do that.
    """
    if validation_status == "accepted":
        return "ACCEPTED"
    return "PROVISIONAL"


# --------------------------------------------------------------------------------------
# Store input: coded DNA statements the pipeline already stored
# --------------------------------------------------------------------------------------


@dataclass(slots=True)
class StoredStatements:
    """What the stored coding yields, including what had to be refused or counted."""

    statements: list[DiscourseStatement] = field(default_factory=list)
    invalid: int = 0
    duplicates: int = 0
    conflicted: list[str] = field(default_factory=list)
    validation: Counter[str] = field(default_factory=Counter)
    stance: Counter[str] = field(default_factory=Counter)
    prompt_versions: Counter[str] = field(default_factory=Counter)
    run_ids: Counter[str] = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "statements": len(self.statements),
            "invalid": self.invalid,
            "duplicates": self.duplicates,
            "conflicted_statements": len(self.conflicted),
            "validation": dict(self.validation),
            "stance": dict(self.stance),
            "prompt_versions": sorted(self.prompt_versions),
            "run_ids": sorted(self.run_ids),
            "notes": list(self.notes),
        }


# --------------------------------------------------------------------------------------
# Store input: observed actor ties that record metadata already carries
# --------------------------------------------------------------------------------------


@dataclass(slots=True)
class StoredRelations:
    """Observed ties only, plus the coverage this corpus could not provide."""

    relations: list[SNARelation] = field(default_factory=list)
    structured_mentions: int = 0
    text_mentions: int = 0
    reposts: int = 0
    unresolved_handles: int = 0
    thread_pointers: int = 0
    notes: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "relations": len(self.relations),
            "structured_mentions": self.structured_mentions,
            "text_mentions": self.text_mentions,
            "reposts": self.reposts,
            "unresolved_handles": self.unresolved_handles,
            "thread_pointers": self.thread_pointers,
            "notes": list(self.notes),
        }
