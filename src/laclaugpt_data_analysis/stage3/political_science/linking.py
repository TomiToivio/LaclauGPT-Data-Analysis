"""Deterministic linking of mentions to identities (#833).

Order of operations, and why the order is the design:

1. **Exact normalised lookup.** Cheapest, and the only step allowed to produce an automatic link without review
   when the name is unambiguous.
2. **Alias and stable-ID lookup.** Same, over the registry's declared alias set.
3. **Fuzzy candidate ranking.** Only for names that survive the first two; blocked by entity type and
   jurisdiction so a Finnish MP is never ranked against a Brazilian party. This step *proposes*.
4. **Abstention.** Below a score threshold, below a margin between the best two candidates, or for a short
   acronym, the result is ``abstained`` and nothing is linked.

The last rule is the one that matters politically. Short acronyms and coalition names are where blind merging
does real damage: "Kok" and "KOK" and a committee abbreviation can look identical to a string metric while
being three different entities. A string score cannot see a party split, a changing affiliation or a group and
its parent party, so this module refuses to guess and queues the case.

Fuzzy scoring uses :mod:`difflib` by default — the pipeline has no RapidFuzz dependency and the issue asks for
existing code to be inspected before new ones are added. A caller may pass ``scorer`` to use RapidFuzz when it
is installed.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from .entities import EntityRecord, EntityRegistry, Mention

#: Names at or below this length are matched exactly only. Acronyms are where false merges concentrate.
ACRONYM_MAX_LEN = 4

_DEFAULT_MIN_SCORE = 0.90
_DEFAULT_MIN_MARGIN = 0.05

_PUNCT = set(".,;:!?\"'()[]{}«»“”‘’—–-")


def fold(text: str) -> str:
    """Matching key: casefolded, de-accented, punctuation-stripped, whitespace-collapsed.

    Used **only** for comparison. The original surface is never rewritten — diacritics are part of a name, and
    a registry that stores "Hyvönen" as "Hyvonen" has lost information it cannot recover.
    """
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = "".join(ch if ch not in _PUNCT else " " for ch in stripped)
    return " ".join(cleaned.split())


def _default_scorer(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    name: str
    score: float


@dataclass
class LinkResult:
    mention_id: str
    entity_id: str | None
    method: str  # exact | alias | fuzzy | abstained | nil
    score: float = 0.0
    margin: float = 0.0
    candidates: tuple[Candidate, ...] = ()
    reason: str = ""
    requires_review: bool = False
    metadata: dict[str, object] = field(default_factory=dict)


def _blocked(entity: EntityRecord, *, entity_type: str | None, jurisdiction: str | None) -> bool:
    if entity_type and entity.entity_type != entity_type:
        return True
    return bool(jurisdiction and entity.jurisdiction != jurisdiction)


def link_mentions(
    mentions: Sequence[Mention],
    registry: EntityRegistry,
    *,
    entity_type: str | None = None,
    jurisdiction: str | None = None,
    min_score: float = _DEFAULT_MIN_SCORE,
    min_margin: float = _DEFAULT_MIN_MARGIN,
    scorer: Callable[[str], float] | None = None,
) -> list[LinkResult]:
    """Link each mention to at most one identity, or abstain."""
    results: list[LinkResult] = []
    for mention in mentions:
        results.append(
            link_one(
                mention,
                registry,
                entity_type=entity_type,
                jurisdiction=jurisdiction,
                min_score=min_score,
                min_margin=min_margin,
                scorer=scorer,
            )
        )
    return results


def link_one(
    mention: Mention,
    registry: EntityRegistry,
    *,
    entity_type: str | None = None,
    jurisdiction: str | None = None,
    min_score: float = _DEFAULT_MIN_SCORE,
    min_margin: float = _DEFAULT_MIN_MARGIN,
    scorer: Callable[[str], float] | None = None,
) -> LinkResult:
    key = fold(mention.surface)
    if not key:
        return LinkResult(mention.mention_id, None, "nil", reason="empty after normalisation")

    pool = [
        e
        for e in registry.active()
        if not _blocked(e, entity_type=entity_type, jurisdiction=jurisdiction)
    ]

    # 1 + 2: exact name and declared alias, including per-language forms.
    #
    # An exact string match is not automatically an unambiguous link: two identities may legitimately declare
    # the same alias (a party and its youth wing both "Kokoomusnuoret"? a person and a committee named after
    # them?). Returning the first registry hit would make registry insertion order decide an identity, so an
    # exact collision abstains like any other ambiguity.
    for method, matches in (
        ("exact", [e for e in pool if key == fold(e.preferred_name)]),
        (
            "alias",
            [
                e
                for e in pool
                if key == fold(e.preferred_name) or any(key == fold(a) for a in e.all_names)
            ],
        ),
    ):
        if len(matches) == 1:
            matches = [e for e in pool if any(key == fold(a) for a in e.all_names)]
        if len(matches) == 1 and matches[0].review_status == "approved":
            return LinkResult(
                mention.mention_id, matches[0].entity_id, method, score=1.0, margin=1.0
            )
        if matches:
            return LinkResult(
                mention.mention_id,
                None,
                "abstained",
                score=1.0,
                margin=0.0,
                candidates=tuple(
                    Candidate(e.entity_id, e.preferred_name, 1.0) for e in matches[:3]
                ),
                reason=f"'{mention.surface}' matches {len(matches)} identities exactly or lacks approval; insertion order is not "
                "evidence of identity",
                requires_review=True,
            )

    # An acronym never links fuzzily: "KOK" is a party, a committee and a chemical formula depending on context.
    if len(key.replace(" ", "")) <= ACRONYM_MAX_LEN:
        return LinkResult(
            mention.mention_id,
            None,
            "abstained",
            reason=f"short name '{mention.surface}' requires an exact match; not linked by similarity",
            requires_review=True,
        )

    # 3: fuzzy ranking, restricted to the blocked pool.
    score_fn = scorer or (lambda other: _default_scorer(key, other))
    ranked: list[Candidate] = []
    for entity in pool:
        best_name, best_score = "", 0.0
        for name in entity.all_names:
            candidate_key = fold(name)
            if len(candidate_key.replace(" ", "")) <= ACRONYM_MAX_LEN:
                continue
            value = score_fn(candidate_key)
            if value > best_score:
                best_name, best_score = name, value
        if best_score > 0:
            ranked.append(Candidate(entity.entity_id, best_name, round(best_score, 4)))

    ranked.sort(key=lambda c: (-c.score, c.entity_id))
    top = ranked[:3]
    if not ranked:
        return LinkResult(
            mention.mention_id, None, "nil", reason="no candidate above zero similarity"
        )

    margin = ranked[0].score - ranked[1].score if len(ranked) > 1 else 1.0
    if ranked[0].score < min_score:
        return LinkResult(
            mention.mention_id,
            None,
            "abstained",
            score=ranked[0].score,
            margin=margin,
            candidates=tuple(top),
            reason=f"best score {ranked[0].score:.3f} below threshold {min_score}",
            requires_review=True,
        )
    if margin < min_margin:
        return LinkResult(
            mention.mention_id,
            None,
            "abstained",
            score=ranked[0].score,
            margin=margin,
            candidates=tuple(top),
            reason=f"margin {margin:.3f} below {min_margin}: two identities are equally plausible",
            requires_review=True,
        )
    return LinkResult(
        mention.mention_id,
        None,
        "fuzzy",
        score=ranked[0].score,
        margin=margin,
        candidates=tuple(top),
        requires_review=True,
    )


def review_queue(results: Iterable[LinkResult]) -> list[LinkResult]:
    """Everything a human must decide: abstentions and every fuzzy link."""
    return [r for r in results if r.requires_review]


def coverage(results: Sequence[LinkResult]) -> dict[str, float]:
    """Report denominators, not just rates: a rate over an unreported base is not a measurement."""
    total = len(results)
    if not total:
        return {"total": 0.0, "linked": 0.0, "abstained": 0.0, "nil": 0.0, "linked_rate": 0.0}
    linked = sum(1 for r in results if r.entity_id)
    abstained = sum(1 for r in results if r.method == "abstained")
    nil = sum(1 for r in results if r.method == "nil")
    return {
        "total": float(total),
        "linked": float(linked),
        "abstained": float(abstained),
        "nil": float(nil),
        "linked_rate": linked / total,
    }
