"""The transparent baseline view: exact terms, located spans, no interpretation.

This is the "lexical/concordance baseline" of the pilot, and its value is that it cannot overreach: it
finds where a term occurs and which terms share a passage, and it says nothing about what the occurrence
means. Frequency and distinctiveness are not hegemony, and a term one speaker repeats is not a coalition.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence

from .model import Candidate, Passage, Span, ViewResult


def _occurrences(text: str, term: str) -> list[Span]:
    """Case-insensitive, whole-word-ish matches, as spans over the original text.

    The span points at the original characters, so a citation shows the source's own casing and
    morphology rather than a normalised form the reader cannot find.
    """
    if not term.strip():
        return []
    pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
    return [Span(start=match.start(), end=match.end()) for match in pattern.finditer(text)]


def concordance(passages: Sequence[Passage], terms: Iterable[str]) -> ViewResult:
    """Every literal occurrence of the given terms, as traceable context candidates."""
    candidates: list[Candidate] = []
    for passage in passages:
        for term in terms:
            for span in _occurrences(passage.text, term):
                candidates.append(
                    Candidate(
                        passage_id=passage.passage_id,
                        signifier=span.slice(passage),
                        span=span,
                        kind="context",
                    )
                )
    return ViewResult(view="lexical:concordance", candidates=tuple(candidates))


def _counts(passages: Sequence[Passage], term: str) -> int:
    return sum(len(_occurrences(passage.text, term)) for passage in passages)


def contrasting_terms(
    a_passages: Sequence[Passage],
    b_passages: Sequence[Passage],
    *,
    vocabulary: Iterable[str],
    min_count: int = 2,
    prior: float = 0.5,
    limit: int = 20,
) -> list[tuple[str, float, int, int]]:
    """Log-odds of a term appearing in corpus A rather than B, with a smoothing prior.

    This is the simple baseline the comment describes ("weighted log-odds"), not Monroe et al.'s full
    informative Dirichlet prior: the smoothing here is a constant, so a term occurring twice in a small
    corpus can still score, and the result must be read within comparable strata. Returns
    ``(term, log_odds, count_a, count_b)`` sorted by magnitude.

    Frequency and distinctiveness are not hegemony, and the caller is expected to compare within
    language/arena/time strata rather than pool them.
    """
    if min_count < 1:
        raise ValueError("min_count must be at least 1")
    scored: list[tuple[str, float, int, int]] = []
    for term in vocabulary:
        count_a = _counts(a_passages, term)
        count_b = _counts(b_passages, term)
        if count_a < min_count and count_b < min_count:
            continue
        log_odds = math.log((count_a + prior) / (count_b + prior))
        scored.append((term, log_odds, count_a, count_b))
    scored.sort(key=lambda row: (-abs(row[1]), row[0]))
    return scored[:limit]


def co_occurring_terms(passage: Passage, *, vocabulary: Iterable[str], anchor: str) -> list[str]:
    """Vocabulary terms that occur in the same passage as the anchor, in order of first appearance.

    Co-occurrence is offered as a *candidate* for a signifier dossier, never as a relation: two words in
    one passage is a reason to look, not a claim that one stands for the other.
    """
    if not _occurrences(passage.text, anchor):
        return []
    found: list[tuple[int, str]] = []
    for term in vocabulary:
        spans = _occurrences(passage.text, term)
        if not spans or term.casefold() == anchor.casefold():
            continue
        found.append((spans[0].start, term))
    return [term for _position, term in sorted(found)]
