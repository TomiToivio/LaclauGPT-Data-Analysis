"""Comparing views over one frozen sample, on the four quantities the comment names.

The pilot asks for attributable precision, traceability to exact spans, abstentions, and "genuinely new
interpretations that survive review". A single accuracy number would hide the trade that matters: a view
that abstains on everything is trivially precise, and a view that produces many novel candidates may be
producing noise the reviewer has to pay for.

The gold set is a human decision recorded *before* model output is seen. Candidates are matched on
``(passage, signifier, kind)``, and a gold entry marked ``negative`` is a human statement that the
passage is not evidence for that relation — a candidate matching it counts as wrong, not as unmatched.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .model import Candidate, GoldSpan, Passage, ViewResult


def _key(candidate: Candidate) -> tuple[str, str, str]:
    return (candidate.passage_id, candidate.signifier.casefold().strip(), candidate.kind)


def _gold_keys(
    gold: Sequence[GoldSpan],
) -> tuple[set[tuple[str, str, str]], set[tuple[str, str, str]]]:
    positive = {
        (item.passage_id, item.signifier.casefold().strip(), item.kind)
        for item in gold
        if not item.negative
    }
    negative = {
        (item.passage_id, item.signifier.casefold().strip(), item.kind)
        for item in gold
        if item.negative
    }
    return positive, negative


@dataclass(frozen=True, slots=True)
class ViewScore:
    """One view's measured behaviour against the frozen gold set."""

    view: str
    candidates: int
    matched_gold: int
    attributable_precision: float
    gold_recall: float
    span_traceability: float
    abstention_rate: float
    novel_candidates: int
    contradicting_candidates: int
    abstention_reasons: dict[str, int]

    def as_record(self) -> dict[str, object]:
        return {
            "view": self.view,
            "candidates": self.candidates,
            "matched_gold": self.matched_gold,
            "attributable_precision": round(self.attributable_precision, 3),
            "gold_recall": round(self.gold_recall, 3),
            "span_traceability": round(self.span_traceability, 3),
            "abstention_rate": round(self.abstention_rate, 3),
            "novel_candidates": self.novel_candidates,
            "contradicting_candidates": self.contradicting_candidates,
            "abstention_reasons": dict(sorted(self.abstention_reasons.items())),
        }


def score_view(
    result: ViewResult,
    gold: Sequence[GoldSpan],
    passages: Sequence[Passage],
    *,
    assume_traceable: bool = False,
) -> ViewScore:
    """Measure one view. ``assume_traceable`` is for views that built their own spans (the lexical one)."""
    by_id = {passage.passage_id: passage for passage in passages}
    positive, negative = _gold_keys(gold)
    keys = [_key(candidate) for candidate in result.candidates]
    matched = [key for key in keys if key in positive]
    contradicting = [key for key in keys if key in negative]
    novel = [key for key in keys if key not in positive and key not in negative]

    if assume_traceable:
        traceable = len(keys)
    else:
        traceable = sum(1 for candidate in result.candidates if not candidate.verify(by_id))

    decided = len(keys) + len(result.abstained)
    return ViewScore(
        view=result.view,
        candidates=len(keys),
        matched_gold=len(matched),
        attributable_precision=(len(matched) / len(keys)) if keys else 0.0,
        gold_recall=(len(set(matched)) / len(positive)) if positive else 0.0,
        span_traceability=(traceable / len(keys)) if keys else 0.0,
        abstention_rate=(len(result.abstained) / decided) if decided else 0.0,
        novel_candidates=len(novel),
        contradicting_candidates=len(contradicting),
        abstention_reasons=_reason_counts(result.abstained),
    )


def _reason_counts(items: Iterable[tuple[str, str]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _ref, reason in items:
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def compare_views(
    sample_id: str,
    passages: Sequence[Passage],
    gold: Sequence[GoldSpan],
    views: Sequence[tuple[ViewResult, bool]],
) -> dict[str, object]:
    """The versioned comparison artefact for one frozen sample.

    ``views`` pairs each result with ``assume_traceable`` (True only for a view that constructed its own
    spans from the passage text). The record is JSON-ready and carries no passage text: a dossier about a
    political sample does not need to republish the sample to compare views.
    """
    scores = [
        score_view(result, gold, passages, assume_traceable=assume) for result, assume in views
    ]
    return {
        "sample_id": sample_id,
        "passage_count": len(passages),
        "gold_items": len(gold),
        "gold_negatives": sum(1 for item in gold if item.negative),
        "views": [score.as_record() for score in scores],
        "writeback": "none",
        "notes": [
            "Precision is attributable precision against a human gold set, not agreement with a model.",
            "A high abstention rate is not a failure; a high precision over a tiny candidate set is not a success.",
            "Novel candidates are the reviewer's queue, not findings.",
        ],
    }
