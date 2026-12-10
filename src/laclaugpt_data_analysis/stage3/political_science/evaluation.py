"""Evaluation for entity resolution (#833): the numbers the issue names, computed the same way twice.

The issue asks for span precision/recall/F1, link precision, coverage, false merges and splits,
NIL/abstention and review workload. Those are easy to compute badly, so this module fixes four rules and
makes them impossible to sidestep:

1. **A metric names its denominator.** Link precision is over *linked* mentions, recall over *gold
   non-NIL* mentions; coverage is over all mentions. Reporting one aggregate hides which failure
   occurred, which is exactly what the issue warns about for span-versus-label disagreement.
2. **Abstention is scored, not ignored.** A mention that abstains where gold had an entity is a missed
   link (in the recall denominator); one that abstains where gold had none is correct behaviour. The two
   are counted separately.
3. **A wrong link is a false merge.** Precision alone cannot tell a system that links everything wrongly
   from one that links a few things well, so wrong links are listed by mention id.
4. **A false split is named at the entity.** If the mentions of one gold entity are attributed to two or
   more predicted identities, the identity system is inconsistent even when every individual mention
   "linked" something. That is reported per gold entity with the predicted ids.

Nothing here decides whether a score is good. A gold set is a researcher's instrument; this module only
refuses to flatter it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Literal, Mapping, Sequence

from .entities import Mention
from .linking import LinkResult

SpanMode = Literal["exact", "overlap"]


@dataclass(frozen=True)
class SpanScore:
    """Span detection, separated from identity because they fail differently."""

    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        total = self.true_positives + self.false_positives
        return self.true_positives / total if total else 0.0

    @property
    def recall(self) -> float:
        total = self.true_positives + self.false_negatives
        return self.true_positives / total if total else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    def as_dict(self) -> dict[str, float | int]:
        return {
            "precision": round(self.precision, 3),
            "recall": round(self.recall, 3),
            "f1": round(self.f1, 3),
            "true_positives": self.true_positives,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
        }


@dataclass(frozen=True)
class LinkReport:
    """Identity linking. Precision over linked, recall over gold entities, abstention kept separate."""

    mentions: int
    linked: int
    correct: int
    wrong: int
    abstained: int
    nil: int
    review_workload: int
    missed: int
    false_merge_mentions: tuple[str, ...] = ()
    false_splits: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def precision(self) -> float:
        total = self.correct + self.wrong
        return self.correct / total if total else 0.0

    @property
    def recall(self) -> float:
        total = self.correct + self.missed
        return self.correct / total if total else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    @property
    def coverage(self) -> float:
        """Share of mentions given an identity, right or wrong. Never a quality measure on its own."""
        return self.linked / self.mentions if self.mentions else 0.0

    @property
    def abstention_rate(self) -> float:
        return self.abstained / self.mentions if self.mentions else 0.0

    @property
    def nil_rate(self) -> float:
        return self.nil / self.mentions if self.mentions else 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "mentions": self.mentions,
            "linked": self.linked,
            "correct": self.correct,
            "wrong": self.wrong,
            "missed": self.missed,
            "precision": round(self.precision, 3),
            "recall": round(self.recall, 3),
            "f1": round(self.f1, 3),
            "coverage": round(self.coverage, 3),
            "abstained": self.abstained,
            "abstention_rate": round(self.abstention_rate, 3),
            "nil": self.nil,
            "nil_rate": round(self.nil_rate, 3),
            "review_workload": self.review_workload,
            "false_merge_mentions": list(self.false_merge_mentions),
            "false_splits": {k: list(v) for k, v in self.false_splits.items()},
        }


def _overlaps(a: Mention, b: Mention) -> bool:
    if a.start >= b.end or b.start >= a.end:
        return False
    intersection = min(a.end, b.end) - max(a.start, b.start)
    union = max(a.end, b.end) - min(a.start, b.start)
    return union > 0 and intersection / union >= 0.5


def score_spans(
    gold: Sequence[Mention],
    predicted: Sequence[Mention],
    *,
    mode: SpanMode = "exact",
) -> SpanScore:
    """Span detection only — identity is ignored here on purpose.

    ``exact`` compares offsets; ``overlap`` accepts a candidate whose intersection over union with the
    gold span is at least 0.5, because a NER model's boundary disagreement and its missing entity are
    different failures and a single exact count conflates them.
    """
    if mode not in ("exact", "overlap"):
        raise ValueError(f"unknown span mode: {mode}")

    matched_gold: set[int] = set()
    true_positives = 0
    for candidate in predicted:
        for index, reference in enumerate(gold):
            if index in matched_gold:
                continue
            hit = (
                candidate.start == reference.start and candidate.end == reference.end
                if mode == "exact"
                else _overlaps(candidate, reference)
            )
            if hit:
                matched_gold.add(index)
                true_positives += 1
                break
    return SpanScore(
        true_positives=true_positives,
        false_positives=len(predicted) - true_positives,
        false_negatives=len(gold) - true_positives,
    )


def score_links(
    gold: Mapping[str, str | None],
    results: Sequence[LinkResult],
) -> LinkReport:
    """Compare links against a gold mapping of ``mention_id -> entity_id | None``.

    ``None`` in gold means the mention has no identity in the registry — an abstention is then correct
    and a link is a false merge. A result whose mention is not in gold is refused rather than ignored:
    an evaluation that silently drops unmatched rows can report any precision it likes.
    """
    known = set(gold)
    seen: set[str] = set()
    unknown = [result.mention_id for result in results if result.mention_id not in known]
    if unknown:
        raise ValueError(f"results for mentions absent from the gold set: {sorted(unknown)}")

    correct = wrong = abstained = nil = review = missed = 0
    false_merges: list[str] = []
    per_gold_entity: dict[str, set[str]] = defaultdict(set)

    for result in results:
        seen.add(result.mention_id)
        reference = gold[result.mention_id]
        if result.entity_id is None:
            if result.method == "nil":
                nil += 1
            else:
                abstained += 1
            if reference is not None:
                missed += 1
            continue
        if reference is not None and result.entity_id == reference:
            correct += 1
            per_gold_entity[reference].add(result.entity_id)
        else:
            wrong += 1
            false_merges.append(result.mention_id)
            if reference is not None:
                per_gold_entity[reference].add(result.entity_id)
        if result.requires_review:
            review += 1

    # Gold mentions with no result at all are misses, not absent rows.
    for mention_id, reference in gold.items():
        if mention_id not in seen and reference is not None:
            missed += 1
            abstained += 1

    splits = {entity: tuple(sorted(ids)) for entity, ids in per_gold_entity.items() if len(ids) > 1}

    return LinkReport(
        mentions=len(gold),
        linked=correct + wrong,
        correct=correct,
        wrong=wrong,
        abstained=abstained,
        nil=nil,
        review_workload=review,
        missed=missed,
        false_merge_mentions=tuple(false_merges),
        false_splits=splits,
    )


def evaluate(
    *,
    gold_mentions: Sequence[Mention],
    predicted_mentions: Sequence[Mention],
    gold_links: Mapping[str, str | None],
    results: Sequence[LinkResult],
    span_mode: SpanMode = "exact",
) -> dict[str, object]:
    """Both halves in one report, because a link score over wrong spans is meaningless."""
    spans = score_spans(gold_mentions, predicted_mentions, mode=span_mode)
    links = score_links(gold_links, results)
    return {
        "span_mode": span_mode,
        "spans": spans.as_dict(),
        "links": links.as_dict(),
        "verdict": _verdict(spans, links),
    }


def _verdict(spans: SpanScore, links: LinkReport) -> str:
    """One sentence a reader can act on, derived from the numbers rather than asserted."""
    if links.mentions == 0:
        return "no gold mentions: nothing evaluated"
    if spans.recall < spans.precision - 0.1:
        return "spans are missed more often than they are wrong: extraction is the bottleneck"
    if links.wrong and links.precision < 0.8:
        return "links are wrong often enough to corrupt a party-level count: tighten the threshold"
    if links.false_splits:
        return "one entity is attributed to several identities: the registry is inconsistent"
    if links.abstention_rate > 0.3:
        return "abstention is high: coverage, not accuracy, is the problem to investigate"
    return "no disqualifying pattern at these thresholds"


def summarise(results: Iterable[LinkResult]) -> dict[str, float]:
    """Counts by method, for a run log. No judgement, no thresholds."""
    counts: dict[str, float] = {}
    for result in results:
        counts[result.method] = counts.get(result.method, 0.0) + 1
    return counts
