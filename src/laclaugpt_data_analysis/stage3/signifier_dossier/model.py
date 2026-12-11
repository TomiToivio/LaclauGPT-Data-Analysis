"""Data model: a passage, a verifiable span, and a candidate that has to point at one."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, model_validator

KIND = Literal["context", "contrast", "opposition"]


@dataclass(frozen=True, slots=True)
class Passage:
    """One public, attributable passage: the unit everything else points into."""

    passage_id: str
    text: str
    speaker: str
    published: str = ""
    url: str = ""
    arena: str = ""
    language: str = ""

    def __post_init__(self) -> None:
        if not self.passage_id.strip():
            raise ValueError("passage_id is required")
        if not self.text.strip():
            raise ValueError(f"{self.passage_id}: empty text")
        if not self.speaker.strip():
            # Attribution is the whole point of the pilot: an unattributed passage cannot support a
            # candidate about who articulated a signifier.
            raise ValueError(f"{self.passage_id}: speaker is required")


class Span(BaseModel):
    """A character range that must equal the text it claims to quote."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> Span:
        if self.end <= self.start:
            raise ValueError("span end must be after start")
        return self

    def slice(self, passage: Passage) -> str:
        return passage.text[self.start : self.end]


class Candidate(BaseModel):
    """A proposed signifier relation, tied to the passage that evidences it."""

    passage_id: str
    signifier: str = Field(min_length=1)
    span: Span
    kind: KIND = "context"
    #: What the candidate is a relation *to*: another signifier for a contrast/opposition, or a short
    #: gloss for context. Empty for a bare occurrence.
    counterpart: str = ""
    note: str = ""

    def verify(self, passages: dict[str, Passage]) -> str:
        """Return "" when the candidate is traceable, else a stable refusal reason.

        The check is that the span exists **and quotes the signifier**. A model that cites a real range
        of the wrong words has produced a citation that looks checkable and is not.
        """
        passage = passages.get(self.passage_id)
        if passage is None:
            return "unknown_passage"
        if self.span.end > len(passage.text):
            return "span_out_of_bounds"
        if self.signifier.casefold() not in self.span.slice(passage).casefold():
            return "signifier_not_in_span"
        return ""


@dataclass(frozen=True, slots=True)
class ViewResult:
    """One view's output over a frozen sample, with its refusals kept."""

    view: str
    candidates: tuple[Candidate, ...] = ()
    abstained: tuple[tuple[str, str], ...] = ()  # (passage_id or candidate ref, reason)
    rejected: tuple[tuple[str, str], ...] = ()  # untraceable candidates and why

    def as_record(self) -> dict[str, object]:
        return {
            "view": self.view,
            "candidates": len(self.candidates),
            "abstained": len(self.abstained),
            "rejected": len(self.rejected),
            "abstention_reasons": _reasons(self.abstained),
            "rejection_reasons": _reasons(self.rejected),
        }


def _reasons(items: tuple[tuple[str, str], ...]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _ref, reason in items:
        counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


@dataclass(frozen=True, slots=True)
class GoldSpan:
    """A human decision on the frozen sample, recorded before any model output is seen."""

    passage_id: str
    signifier: str
    kind: KIND
    span: Span | None = None
    counterpart: str = ""
    #: Set when the annotator decided the passage is *not* evidence for that signifier relation.
    negative: bool = False


@dataclass(frozen=True, slots=True)
class DossierReport:
    """The versioned comparison artefact. Never written into canonical records."""

    sample_id: str
    passage_count: int
    views: tuple[dict[str, object], ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = ()

    def as_record(self) -> dict[str, object]:
        return {
            "sample_id": self.sample_id,
            "passage_count": self.passage_count,
            "views": list(self.views),
            "notes": list(self.notes),
            "writeback": "none",
        }
