"""The symbolic view: constraints that can only refuse, never interpret.

The comment's guardrail for symbolic AI is blunt: *"A graph that validates is well formed, not
empirically true."* So this view does not score, rank or improve a candidate. It checks the properties a
candidate must have before a human may read it — a located span, an attributed speaker, no
self-relation — and it abstains, with a stable reason, where the evidence is insufficient or conflicting.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from .model import Candidate, Passage, ViewResult


def validate(
    candidates: Sequence[Candidate],
    passages: Sequence[Passage],
    *,
    require_attribution: bool = True,
) -> ViewResult:
    """Accept traceable, non-conflicting candidates; abstain or reject the rest.

    Rejection is for candidates that cannot be checked at all (a span that does not exist, or that does
    not quote the signifier it claims). Abstention is for candidates that *are* checkable but whose
    reading is not settled: two incompatible counterparts for the same signifier in the same passage, or
    a relation of a signifier to itself.
    """
    by_id = {passage.passage_id: passage for passage in passages}
    accepted: list[Candidate] = []
    abstained: list[tuple[str, str]] = []
    rejected: list[tuple[str, str]] = []

    counter: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for candidate in candidates:
        reason = candidate.verify(by_id)
        if reason:
            rejected.append((f"{candidate.passage_id}:{candidate.signifier}", reason))
            continue
        if require_attribution and not by_id[candidate.passage_id].speaker.strip():
            abstained.append(
                (f"{candidate.passage_id}:{candidate.signifier}", "missing_attribution")
            )
            continue
        if (
            candidate.counterpart
            and candidate.counterpart.casefold() == candidate.signifier.casefold()
        ):
            abstained.append((f"{candidate.passage_id}:{candidate.signifier}", "self_relation"))
            continue
        if candidate.counterpart:
            counter[(candidate.passage_id, candidate.signifier.casefold(), candidate.kind)].add(
                candidate.counterpart.casefold()
            )
        accepted.append(candidate)

    # A signifier related to two different counterparts in the same passage is a case for review, not a
    # candidate: choosing one would be the interpretation this view exists to avoid.
    conflicting = {key for key, counterparts in counter.items() if len(counterparts) > 1}
    if conflicting:
        kept: list[Candidate] = []
        for candidate in accepted:
            key = (candidate.passage_id, candidate.signifier.casefold(), candidate.kind)
            if key in conflicting:
                abstained.append(
                    (f"{candidate.passage_id}:{candidate.signifier}", "conflicting_counterpart")
                )
                continue
            kept.append(candidate)
        accepted = kept

    return ViewResult(
        view="symbolic:constraints",
        candidates=tuple(accepted),
        abstained=tuple(abstained),
        rejected=tuple(rejected),
    )
