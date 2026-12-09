"""Optional enrichment adapters: spaCy and a topic classifier seam (#841).

Both are optional by construction. The deterministic baseline decides everything; an adapter may
add evidence, and when it is missing or fails the run continues with the baseline and records that
the adapter was not used. An adapter may never turn a hold into an approval on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence


@dataclass(frozen=True)
class AdapterStatus:
    name: str
    available: bool
    version: str = ""
    note: str = ""


@dataclass
class SpacyEnrichment:
    status: AdapterStatus
    entities: list[dict[str, Any]] = field(default_factory=list)
    lemmas: list[str] = field(default_factory=list)


def spacy_available() -> AdapterStatus:
    try:
        import spacy  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001 - absence is the normal case
        return AdapterStatus("spacy", False, note="spaCy not installed; baseline only")
    return AdapterStatus("spacy", True, version=getattr(spacy, "__version__", ""))


def enrich_with_spacy(
    text: str,
    language: str,
    *,
    model_for: Mapping[str, str] | None = None,
    max_chars: int = 20_000,
) -> SpacyEnrichment:
    """NER and lemmas when a language model exists for this language.

    ``model_for`` maps an ISO code to a spaCy model name (``fi`` → ``fi_core_news_sm``). A language
    with no configured model is not an error: it simply gets no spaCy evidence.
    """
    status = spacy_available()
    if not status.available:
        return SpacyEnrichment(status)
    mapping = dict(model_for or {})
    model_name = mapping.get(language.casefold())
    if not model_name:
        return SpacyEnrichment(
            AdapterStatus("spacy", False, status.version, f"no model configured for {language!r}")
        )
    try:
        import spacy  # type: ignore[import-not-found]

        nlp = spacy.load(model_name)
        doc = nlp(text[:max_chars])
    except Exception as exc:  # noqa: BLE001 - a broken model must not fail a batch
        return SpacyEnrichment(
            AdapterStatus(
                "spacy", False, status.version, f"model unavailable: {type(exc).__name__}"
            )
        )

    entities = [
        {"text": ent.text, "label": ent.label_, "start": ent.start_char, "end": ent.end_char}
        for ent in doc.ents
    ]
    lemmas = [token.lemma_ for token in doc if not token.is_space]
    return SpacyEnrichment(AdapterStatus("spacy", True, status.version), entities, lemmas)


class TopicClassifier(Protocol):
    """A seam for encoder/SetFit/LLM topic classifiers. Return `{topic_id: score}` in [0, 1]."""

    name: str
    version: str

    def classify(self, text: str, *, language: str, topics: Sequence[str]) -> dict[str, float]: ...


@dataclass(frozen=True)
class NullClassifier:
    """The baseline: no model, no scores. Present so the seam is explicit rather than implicit."""

    name: str = "null"
    version: str = "0"

    def classify(self, text: str, *, language: str, topics: Sequence[str]) -> dict[str, float]:
        return {}
