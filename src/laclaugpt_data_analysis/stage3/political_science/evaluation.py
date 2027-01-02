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
5. **A span is scored inside its source unit.** Two identical offsets in two different documents are two
   different mentions; pooling them would turn a document boundary into a phantom match. Matching is
   one-to-one, deterministic, and independent of the order the input lists arrive in.
6. **One result row per mention.** A producer that emits two rows for the same mention is refused rather than
   silently collapsed: keeping one hides the defect and keeping both inflates coverage above 1.0.
7. **A review flag is counted whether or not a link was selected.** Workload is what a reviewer must look at,
   not what the linker decided to attach.

A link attached to a mention outside the gold frame is refused, so a report produced by :func:`evaluate` is
conditional on its gold frame: it scores identities for mentions a researcher already adjudicated, and it does not
estimate how many detected spans were never adjudicated. Report that separately.

Nothing here decides whether a score is good. A gold set is a researcher's instrument; this module only
refuses to flatter it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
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


def _span_key(mention: Mention, *, with_offsets: bool) -> tuple:
    """The unit a span is comparable in: one document, one revision, and (for exact mode) the offsets."""
    return (
        (mention.source_id, mention.source_revision, mention.start, mention.end)
        if with_offsets
        else (mention.source_id, mention.source_revision)
    )


def score_spans(
    gold: Sequence[Mention],
    predicted: Sequence[Mention],
    *,
    mode: SpanMode = "exact",
) -> SpanScore:
    """Span detection only — identity is ignored here on purpose.

    ``exact`` compares offsets *within a source unit*; ``overlap`` accepts a candidate whose intersection over
    union with the gold span is at least 0.5, again only inside the same ``(source_id, source_revision)``.
    Two documents routinely start with the same words at the same offset, and a scorer that matches across that
    boundary reports a phantom true positive. Matching is one-to-one and order-independent: candidates are
    sorted before they are matched, so shuffling the input cannot change the score.
    """
    if mode not in ("exact", "overlap"):
        raise ValueError(f"unknown span mode: {mode}")

    if mode == "exact":
        gold_counts = Counter(_span_key(mention, with_offsets=True) for mention in gold)
        predicted_counts = Counter(_span_key(mention, with_offsets=True) for mention in predicted)
        true_positives = sum(
            min(count, predicted_counts.get(key, 0)) for key, count in gold_counts.items()
        )
    else:
        matched_gold: set[int] = set()
        true_positives = 0
        for candidate in sorted(
            predicted, key=lambda m: (*_span_key(m, with_offsets=True), m.mention_id)
        ):
            for index, reference in enumerate(gold):
                if index in matched_gold:
                    continue
                if _span_key(candidate, with_offsets=False) != _span_key(
                    reference, with_offsets=False
                ):
                    continue
                if not _overlaps(candidate, reference):
                    continue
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
    and a link is a false merge. A result whose mention is not in gold, or two result rows for one mention,
    is refused rather than ignored or collapsed: an evaluation that silently drops or de-duplicates rows can
    report any precision it likes.

    A wrong link to a mention whose gold entity is known is counted twice on purpose — as a false merge in the
    precision denominator and as a missed link in the recall denominator. The mention did receive an identity and
    that identity was wrong, so the correct link did not happen; scoring it as neither would let a system link
    everything wrongly and still show full recall.
    """
    known = set(gold)
    seen: set[str] = set()
    unknown = [result.mention_id for result in results if result.mention_id not in known]
    if unknown:
        raise ValueError(f"results for mentions absent from the gold set: {sorted(unknown)}")
    duplicates = sorted(
        mention_id
        for mention_id, count in Counter(r.mention_id for r in results).items()
        if count > 1
    )
    if duplicates:
        raise ValueError(f"duplicate result rows for mentions: {duplicates}")

    correct = wrong = abstained = nil = review = missed = 0
    false_merges: list[str] = []
    per_gold_entity: dict[str, set[str]] = defaultdict(set)

    for result in results:
        seen.add(result.mention_id)
        # Before any branch: a flagged mention is review work whether the linker attached something or not.
        if result.requires_review:
            review += 1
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
                missed += 1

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
