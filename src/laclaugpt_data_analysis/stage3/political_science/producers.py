"""Mention producers: spaCy baseline, alias ruler, and a no-op (#833).

The issue asks for a "local spaCy language-specific NER on original text, transcripts and OCR" baseline and for
spaCy EntityRuler/PhraseMatcher over approved aliases to be compared against it. Both are producers of
**mentions**, not of identities: an extractor says *this span, at this offset, in this language*, and nothing
about who the span refers to.

spaCy is not a dependency of this repository, so the interface is duck-typed and the tests use a stand-in
pipeline. That keeps the extraction contract testable without pretending the library is installed, and it means
a producer for ASR or OCR text can be added without touching the linking layer.

The one rule that is not negotiable here: **offsets refer to a named source revision.** A span without its
revision cannot be re-checked, and a mention whose offsets cannot be re-checked is not evidence.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .entities import Mention


class MentionProducer(Protocol):
    name: str

    def extract(
        self,
        text: str,
        *,
        language: str,
        source_id: str,
        source_revision: str,
        evidence_id: str = "",
    ) -> Sequence[Mention]: ...


def _mention(
    text: str,
    start: int,
    end: int,
    *,
    language: str,
    source_id: str,
    source_revision: str,
    evidence_id: str,
    method: str,
    mention_id: str,
    role: str = "unassigned",
) -> Mention:
    surface = text[start:end]
    return Mention(
        mention_id=mention_id,
        surface=surface,
        start=start,
        end=end,
        language=language,
        source_id=source_id,
        source_revision=source_revision,
        evidence_id=evidence_id,
        extraction_method=method,  # type: ignore[arg-type]
        role=role,  # type: ignore[arg-type]
    )


@dataclass
class SpacyNerProducer:
    """Wrap a spaCy ``Language`` pipeline as a mention producer.

    ``pipeline`` is whatever object spaCy returned; it is called as ``pipeline(text)`` and expected to expose
    ``ents``. The class is deliberately not typed against spaCy so the module imports without it.
    """

    pipeline: Any
    name: str = "spacy-ner"
    #: Labels to keep, when a study only cares about persons and organisations.
    keep_labels: tuple[str, ...] = ()

    def extract(
        self,
        text: str,
        *,
        language: str,
        source_id: str,
        source_revision: str,
        evidence_id: str = "",
    ) -> Sequence[Mention]:
        if not source_revision:
            raise ValueError("a mention producer needs the source revision the offsets refer to")
        doc = self.pipeline(text)
        out: list[Mention] = []
        for entity in getattr(doc, "ents", ()):
            label = getattr(entity, "label_", "")
            if self.keep_labels and label not in self.keep_labels:
                continue
            start, end = int(entity.start_char), int(entity.end_char)
            if text[start:end] != entity.text:
                # A pipeline whose offsets disagree with the text is a pipeline whose offsets cannot be trusted.
                raise ValueError(
                    f"{self.name}: span {start}:{end} yields {text[start:end]!r} but the pipeline reported "
                    f"{entity.text!r} — offsets and text disagree, so the span cannot be trusted"
                )
            out.append(
                _mention(
                    text,
                    start,
                    end,
                    language=language,
                    source_id=source_id,
                    source_revision=source_revision,
                    evidence_id=evidence_id,
                    method="spacy",
                    mention_id=f"{source_id}:{source_revision}:{start}:{end}",
                )
            )
        return out


@dataclass
class AliasRulerProducer:
    """Approved-alias matching, the comparison baseline the issue asks for.

    Longest alias first, and no overlap: if two approved aliases cover the same characters the longer one wins,
    because the shorter is usually its abbreviation and matching the abbreviation first would hide the full form.
    """

    aliases: tuple[str, ...] = ()
    name: str = "alias-ruler"
    case_sensitive: bool = False
    _ordered: tuple[str, ...] = field(default=(), init=False, repr=False)

    def __post_init__(self) -> None:
        self._ordered = tuple(sorted(set(self.aliases), key=lambda a: (-len(a), a)))

    def extract(
        self,
        text: str,
        *,
        language: str,
        source_id: str,
        source_revision: str,
        evidence_id: str = "",
    ) -> Sequence[Mention]:
        if not source_revision:
            raise ValueError("a mention producer needs the source revision the offsets refer to")
        haystack = text if self.case_sensitive else text.casefold()
        taken: list[tuple[int, int]] = []
        found: list[Mention] = []
        for alias in self._ordered:
            needle = alias if self.case_sensitive else alias.casefold()
            start = haystack.find(needle)
            while start != -1:
                end = start + len(alias)
                if not any(start < t_end and t_start < end for t_start, t_end in taken):
                    taken.append((start, end))
                    found.append(
                        _mention(
                            text,
                            start,
                            end,
                            language=language,
                            source_id=source_id,
                            source_revision=source_revision,
                            evidence_id=evidence_id,
                            method="entity_ruler",
                            mention_id=f"{source_id}:{source_revision}:{start}:{end}",
                        )
                    )
                start = haystack.find(needle, start + 1)
        return sorted(found, key=lambda m: (m.start, m.end))


@dataclass
class NullProducer:
    """Records nothing. The default when no producer is configured, so an unconfigured run extracts nothing
    rather than silently choosing a method."""

    name: str = "null"

    def extract(
        self,
        text: str,
        *,
        language: str,
        source_id: str,
        source_revision: str,
        evidence_id: str = "",
    ) -> Sequence[Mention]:
        return ()


def compare_producers(
    producers: Iterable[MentionProducer],
    text: str,
    *,
    language: str,
    source_id: str,
    source_revision: str,
    evidence_id: str = "",
) -> dict[str, list[Mention]]:
    """Run each producer over the same text, keyed by producer name.

    The issue asks for the two methods to be *compared*, not blended: a comparison that merged their output
    would make it impossible to say which method found a span, and the disagreement is the finding.
    """
    return {
        producer.name: list(
            producer.extract(
                text,
                language=language,
                source_id=source_id,
                source_revision=source_revision,
                evidence_id=evidence_id,
            )
        )
        for producer in producers
    }
