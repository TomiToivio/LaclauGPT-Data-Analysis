"""Multi-label topic classification against a versioned, researcher-controlled taxonomy.

The baseline is keyword/lemma rules per language. It is deliberately dumb and auditable: a topic
label is only ever produced by a rule a researcher wrote, and the rule that fired is recorded. An
encoder or SetFit classifier can be compared against this baseline later (issue #273), but it does
not replace it — a baseline you cannot read is not a baseline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Mapping

from .textnorm import normalize

#: A topic needs this share of its keywords present, or the strongest single keyword plus one more.
DEFAULT_THRESHOLD = 0.34


@dataclass(frozen=True)
class TopicRule:
    topic_id: str
    label: str
    keywords: tuple[str, ...]
    languages: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()

    def applies_to(self, language: str) -> bool:
        return not self.languages or not language or language in self.languages


@dataclass(frozen=True)
class TopicMatch:
    topic_id: str
    label: str
    score: float
    matched: tuple[str, ...]


class TopicTaxonomy:
    def __init__(
        self, rules: Iterable[TopicRule], *, version: str = "", threshold: float = DEFAULT_THRESHOLD
    ) -> None:
        self.rules = tuple(rules)
        self.version = version
        self.threshold = threshold

    def __len__(self) -> int:
        return len(self.rules)

    @classmethod
    def from_config(cls, config: Mapping[str, object]) -> TopicTaxonomy:
        rules = []
        for row in config.get("topics") or ():  # type: ignore[union-attr]
            row = dict(row)  # type: ignore[arg-type]
            topic_id = str(row["id"])
            label = str(row.get("label") or topic_id)
            excludes = tuple(str(word) for word in row.get("excludes") or ())
            synonyms = row.get("synonyms") or {}
            if isinstance(synonyms, Mapping) and synonyms:
                # Per-language synonym settings (#313): one topic id, one keyword list per
                # language. The lists are NOT gated by the detected language — the local langid
                # returns ``und`` for languages without a stopword profile (Polish, Hungarian, …)
                # and a script code (``cyrillic``) for others, so a language gate would silently
                # never fire. Presence of the terms is the evidence; the merger by topic id keeps
                # one report per topic.
                for words in synonyms.values():
                    rules.append(
                        TopicRule(
                            topic_id=topic_id,
                            label=label,
                            keywords=tuple(str(word) for word in words or ()),
                            excludes=excludes,
                        )
                    )
                shared = row.get("keywords") or ()
                if shared:
                    rules.append(
                        TopicRule(
                            topic_id=topic_id,
                            label=label,
                            keywords=tuple(str(word) for word in shared),
                            excludes=excludes,
                        )
                    )
                continue
            rules.append(
                TopicRule(
                    topic_id=topic_id,
                    label=label,
                    keywords=tuple(str(word) for word in row.get("keywords") or ()),
                    languages=tuple(str(code) for code in row.get("languages") or ()),
                    excludes=excludes,
                )
            )
        threshold = config.get("threshold")
        return cls(
            rules,
            version=str(config.get("version") or ""),
            threshold=float(threshold) if isinstance(threshold, int | float) else DEFAULT_THRESHOLD,
        )


def _keyword_present(folded: str, word: str) -> bool:
    """Match a keyword against folded text, tolerating Finnish/Swedish inflection.

    A closed keyword list cannot enumerate ``tekoäly``, ``tekoälyn``, ``tekoälystä`` and
    ``tekoälyyn``. For words of five letters or more the match therefore allows a short suffix —
    four characters, which covers the Finnish case endings — while still refusing to match inside a
    longer unrelated word. Short keywords keep exact boundaries, because a three-letter stem with a
    free suffix matches everything.
    """
    needle = normalize(word)
    if not needle:
        return False
    if needle[0].isalnum() and needle[-1].isalnum():
        if len(needle) >= 5:
            return re.search(rf"(?<!\w){re.escape(needle)}\w{{0,4}}(?!\w)", folded) is not None
        return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", folded) is not None
    return needle in folded


def classify_topics(text: str, taxonomy: TopicTaxonomy, *, language: str = "") -> list[TopicMatch]:
    """Return every topic whose rules fire, with the keywords that fired and a coverage score."""
    folded = normalize(text)
    if not folded:
        return []

    merged: dict[str, TopicMatch] = {}
    for rule in taxonomy.rules:
        if not rule.applies_to(language):
            continue
        if rule.excludes and any(_keyword_present(folded, word) for word in rule.excludes):
            continue
        hits = tuple(word for word in rule.keywords if _keyword_present(folded, word))
        if not hits:
            continue
        score = len(hits) / max(1, len(rule.keywords))
        if len(hits) < 2 and score < taxonomy.threshold:
            continue
        candidate = TopicMatch(
            topic_id=rule.topic_id,
            label=rule.label,
            score=round(min(1.0, score), 3),
            matched=hits,
        )
        # Per-language synonym rules share one topic id; merge them so a topic is reported once.
        existing = merged.get(rule.topic_id)
        if existing is None:
            merged[rule.topic_id] = candidate
        else:
            merged[rule.topic_id] = TopicMatch(
                topic_id=existing.topic_id,
                label=existing.label,
                score=max(existing.score, candidate.score),
                matched=tuple(dict.fromkeys(existing.matched + candidate.matched)),
            )
    return sorted(merged.values(), key=lambda match: match.score, reverse=True)
