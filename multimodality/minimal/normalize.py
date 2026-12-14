"""Deterministic label normalisation for the minimal record (#905).

Entity resolution here is a *supporting operation*, not a scientific stage: it groups
spellings of one name so later counts do not split it, and it never decides that two
different names are the same entity.

The rules are deliberately boring and reversible:

1. Normalise: casefold, unify whitespace, drop surrounding punctuation, keep letters
   (including Finnish ä/ö and any other script), digits, inner hyphens and apostrophes.
2. Merge on an exact normalised match — always safe.
3. Otherwise merge only when the similarity ratio is at least ``threshold`` (0.93) and
   both labels are at least four characters long after normalisation. The threshold is
   deliberately above the 0.90 that would merge "Marin" with "Marina" (0.909): a
   one-letter surname difference is usually a different person, while a transposition
   inside a long name ("Perussuomaliaset" / "Perussuomalaiset") still reaches 0.97.
4. Keep the first spelling seen as the canonical label, record the raw label, the score
   and the method, so a reviewer can undo any merge.

Fuzzy matching therefore only absorbs surface variation (spacing, case, punctuation,
a typo). Party aliases such as Perussuomalaiset / Finns Party are *not* inferred here;
they belong to the codebook, with a human decision behind them.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

MIN_MERGE_LENGTH = 4
DEFAULT_THRESHOLD = 0.93

_EDGE_PUNCTUATION = re.compile(r"^[^\w]+|[^\w]+$", re.UNICODE)
_WHITESPACE = re.compile(r"\s+", re.UNICODE)
_KEEP = re.compile(r"[^\w\-' ]+", re.UNICODE)


def normalize_label(label: str) -> str:
    """A comparable form of a label: case, spacing and punctuation removed."""
    text = unicodedata.normalize("NFC", str(label or "")).casefold()
    text = _KEEP.sub(" ", text)
    text = _WHITESPACE.sub(" ", text).strip()
    return _EDGE_PUNCTUATION.sub("", text)


def _ratio(left: str, right: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, left, right).ratio()


def canonicalize(
    labels: Iterable[str],
    *,
    known: Iterable[str] = (),
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[list[str], list[dict]]:
    """Group label spellings; return the canonical labels and the merges applied.

    ``known`` seeds the registry with labels already stored from earlier runs, so a
    rerun keeps the canonical form a corpus has already been annotated with. The
    registry is matched by normalised form, never by model output order.
    """
    registry: dict[str, str] = {}
    for label in known:
        key = normalize_label(label)
        if key:
            registry.setdefault(key, label.strip())

    canonical: list[str] = []
    merges: list[dict] = []
    for raw in labels:
        text = str(raw or "").strip()
        if not text:
            continue
        key = normalize_label(text)
        if not key:
            continue
        if key in registry:
            target = registry[key]
            if target != text:
                merges.append({"raw": text, "canonical": target, "score": 1.0, "method": "exact"})
            if target not in canonical:
                canonical.append(target)
            continue
        if len(key) >= MIN_MERGE_LENGTH:
            best_key, best_score = "", 0.0
            for candidate_key in registry:
                if len(candidate_key) < MIN_MERGE_LENGTH:
                    continue
                score = _ratio(key, candidate_key)
                if score > best_score:
                    best_key, best_score = candidate_key, score
            if best_key and best_score >= threshold:
                target = registry[best_key]
                merges.append(
                    {
                        "raw": text,
                        "canonical": target,
                        "score": round(best_score, 4),
                        "method": "fuzzy",
                    }
                )
                if target not in canonical:
                    canonical.append(target)
                continue
        registry[key] = text
        if text not in canonical:
            canonical.append(text)
    return canonical, merges
