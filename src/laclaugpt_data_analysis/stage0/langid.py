"""Language identification that refuses to guess.

A source-provided language is a *hint*, never ground truth: platforms mislabel Finnish/Swedish posts
and short captions carry almost no signal. The detector therefore returns an explicit
``confidence``, the alternatives it considered, whether the text looks code-switched, and
``unknown`` when the evidence does not support a claim.

The default is a deterministic stopword-and-script profile. If ``lingua`` or ``fasttext`` is
installed it is used as a second opinion and the disagreement is recorded — a detector that silently
prefers one library cannot be audited later.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textnorm import has_nordic_letters, normalize

#: Minimum letter count before a language claim is meaningful at all.
MIN_LETTERS = 12
#: A winner must beat the runner-up by this share of its own score, or the guess is "uncertain".
MARGIN = 0.15

_SCRIPTS = {
    "cyrillic": re.compile(r"[\u0400-\u04ff]"),
    "arabic": re.compile(r"[\u0600-\u06ff]"),
    "hebrew": re.compile(r"[\u0590-\u05ff]"),
    "han": re.compile(r"[\u4e00-\u9fff]"),
    "kana": re.compile(r"[\u3040-\u30ff]"),
    "hangul": re.compile(r"[\uac00-\ud7af]"),
}

_PROFILES: dict[str, tuple[str, ...]] = {
    "fi": (
        "ja",
        "on",
        "ei",
        "että",
        "kun",
        "joka",
        "mutta",
        "myös",
        "tämä",
        "sen",
        "ole",
        "ollut",
        "kanssa",
        "mukaan",
        "tekoäly",
        "hallitus",
        "suomi",
        "suomen",
        "voi",
        "nyt",
    ),
    "sv": (
        "och",
        "att",
        "är",
        "för",
        "med",
        "som",
        "det",
        "den",
        "inte",
        "på",
        "av",
        "till",
        "har",
        "om",
        "men",
        "även",
        "vi",
        "kan",
    ),
    # English needs the widest list: it is the language this project's short captions are most often
    # written in, and a sentence that scores zero is *unknown* rather than English. Proper nouns were
    # removed from every profile — "Finland" in a Swedish list made every English sentence about
    # Finland Swedish.
    "en": (
        "the",
        "and",
        "of",
        "to",
        "in",
        "is",
        "that",
        "for",
        "with",
        "on",
        "as",
        "are",
        "this",
        "be",
        "by",
        "it",
        "from",
        "ai",
        "not",
        "will",
        "a",
        "an",
        "about",
        "how",
        "who",
        "what",
        "when",
        "where",
        "why",
        "than",
        "then",
        "they",
        "we",
        "you",
        "i",
        "my",
        "our",
        "its",
        "their",
        "have",
        "has",
        "had",
        "was",
        "were",
        "been",
        "these",
        "those",
        "but",
        "or",
        "if",
        "so",
        "no",
        "more",
        "most",
        "some",
        "any",
        "all",
        "can",
        "could",
        "would",
        "should",
        "may",
        "might",
        "must",
        "do",
        "does",
        "did",
        "there",
        "here",
        "which",
        "while",
        "into",
        "over",
        "after",
        "before",
        "between",
        "through",
        "during",
        "without",
        "within",
        "against",
        "also",
        "only",
        "just",
        "now",
        "still",
        "already",
        "because",
        "since",
        "although",
        "however",
        "therefore",
    ),
    "de": ("der", "die", "und", "ist", "nicht", "mit", "den", "sich", "auf", "für"),
    "fr": ("le", "la", "les", "et", "est", "des", "une", "pour", "dans", "pas"),
    "es": ("el", "la", "los", "y", "es", "que", "para", "con", "una", "por"),
}


@dataclass(frozen=True)
class LanguageGuess:
    """The language evidence for one text, including the refusal to decide."""

    code: str
    confidence: float
    alternatives: tuple[tuple[str, float], ...] = ()
    detector: str = "stopword-profile"
    source_hint: str = ""
    mixed: bool = False
    uncertain: bool = False
    reasons: tuple[str, ...] = field(default=())

    @property
    def unknown(self) -> bool:
        return self.code in ("", "und")


def _script_of(text: str) -> str:
    for name, pattern in _SCRIPTS.items():
        if len(pattern.findall(text)) >= 3:
            return name
    return "latin"


def _score_profiles(tokens: list[str]) -> dict[str, float]:
    """Score each language profile, tolerating inflection in the tokens themselves.

    Finnish and Swedish inflect heavily, so ``tekoälyn`` must count for ``tekoäly``. A token matches a
    profile word exactly, or — for words of five letters or more — as a prefix followed by at most
    four characters.
    """
    scores: dict[str, float] = {}
    total = len(tokens) or 1
    for code, words in _PROFILES.items():
        hits = 0
        for token in tokens:
            for word in words:
                if token == word or (
                    len(word) >= 5 and token.startswith(word) and len(token) - len(word) <= 4
                ):
                    hits += 1
                    break
        if hits:
            scores[code] = hits / total
    return scores


def _optional_second_opinion(text: str) -> tuple[str, str] | None:
    """Return (code, detector) from Lingua or fastText when installed, else None."""
    try:  # pragma: no cover - depends on optional install
        from lingua import LanguageDetectorBuilder  # type: ignore[import-not-found]

        detector = LanguageDetectorBuilder.from_all_languages().build()
        value = detector.detect_language_of(text)
        if value is None:
            return None
        return value.iso_code_639_1.name.lower(), "lingua"
    except Exception:  # noqa: BLE001 - optional dependency, any failure means "not available"
        pass
    try:  # pragma: no cover - depends on optional install
        import fasttext  # type: ignore[import-not-found]

        model = fasttext.load_model("lid.176.ftz")
        labels, probs = model.predict(text.replace("\n", " "), k=1)
        return labels[0].replace("__label__", ""), "fasttext"
    except Exception:  # noqa: BLE001
        return None


def detect_language(text: str, *, source_hint: str = "") -> LanguageGuess:
    """Identify the language of ``text`` or say that the evidence is insufficient."""
    body = normalize(text, casefold=True)
    letters = [ch for ch in body if ch.isalpha()]
    if len(letters) < MIN_LETTERS:
        return LanguageGuess(
            code="und",
            confidence=0.0,
            source_hint=source_hint,
            uncertain=True,
            reasons=("insufficient_text",),
        )

    script = _script_of(body)
    if script != "latin":
        return LanguageGuess(
            code=script,
            confidence=0.9,
            detector="script-detection",
            source_hint=source_hint,
            reasons=(f"non_latin_script:{script}",),
        )

    tokens = [token for token in re.split(r"[^\w\u00c0-\u024f]+", body) if token]
    scores = _score_profiles(tokens)
    if not scores:
        return LanguageGuess(
            code="und",
            confidence=0.0,
            detector="stopword-profile",
            source_hint=source_hint,
            uncertain=True,
            reasons=("no_profile_match",),
        )

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_code, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    confidence = min(0.95, 0.35 + best * 1.5)

    reasons: list[str] = []
    uncertain = False
    if best - second < MARGIN:
        uncertain = True
        reasons.append("low_margin")
    # A Nordic letter with no Nordic vocabulary is a common code-switch shape.
    if has_nordic_letters(body) and best_code not in ("fi", "sv"):
        reasons.append("nordic_letters_without_nordic_profile")

    mixed = len(ranked) > 1 and second >= best * 0.6
    if mixed:
        reasons.append("mixed_language")

    second_opinion = _optional_second_opinion(body)
    detector = "stopword-profile"
    if second_opinion is not None:
        other_code, other_detector = second_opinion
        detector = f"stopword-profile+{other_detector}"
        if other_code != best_code:
            reasons.append(f"detector_disagreement:{other_detector}={other_code}")
            uncertain = True

    if source_hint and source_hint.casefold() not in (best_code, ""):
        reasons.append(f"source_hint_disagrees:{source_hint.casefold()}")

    return LanguageGuess(
        code=best_code,
        confidence=round(confidence, 3),
        alternatives=tuple((code, round(score, 3)) for code, score in ranked[:3]),
        detector=detector,
        source_hint=source_hint,
        mixed=mixed,
        uncertain=uncertain,
        reasons=tuple(reasons),
    )
