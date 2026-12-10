"""Stage 0 as one callable pipeline with heavy, honest logging (#273).

The pipeline is the four steps the owner asked for, driven by `Stage0Settings`:

1. language — English and Finnish; anything else is a *decision*, not an execution path
2. spaCy NER — entities recorded, never used to filter
3. the light local model — which study signifiers the post actually uses
4. a decision — approved / drop / hold

**With filtering off, nothing is dropped.** The decision is still computed and stored as
`would_drop`, the routing stays `approved`, and the record continues into the ordinary pipeline.
That is the test phase: see what the gate *thinks* without letting it act. With filtering on, a
`drop` becomes `routing: rejected` and the dispatch guard refuses it.

Every step logs at DEBUG, including the text length, the detected language and its confidence, the
entity count, the signifiers asked for and found, and the reason codes — because the point of this
phase is to read the log and decide whether the gate is any good.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from preprocessing.signifiers import SignifierList
from preprocessing.step_0_preprocess import (
    REASON_INSUFFICIENT_TEXT,
    REASON_LANGUAGE_NOT_ALLOWED,
    REASON_LANGUAGE_UNKNOWN,
    REASON_NO_SIGNIFIER,
    normalize_entities,
)
from preprocessing.step_0_preprocess import extract_signifiers as _extract_signifiers

from .langid import detect_language
from .settings import Stage0Settings

LOGGER = logging.getLogger("laclaugpt.stage0.pipeline")

PROCESSING_LANGUAGES = ("en", "fi")
MIN_TEXT_CHARS = 12


@dataclass
class Stage0Outcome:
    """One record's Stage 0 result, in the shape stored as `stage_0` on the record."""

    source_id: str
    status: str = "completed"
    language: str = "und"
    language_confidence: float = 0.0
    language_detector: str = "stopword-profile"
    language_allowed: bool = False
    entities: list[str] = field(default_factory=list)
    signifiers: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    decision: str = "approved"  # what the rules concluded
    routing: str = "approved"  # what actually happens (differs when filtering is off)
    would_drop: bool = False
    reason_codes: list[str] = field(default_factory=list)
    matched_rules: list[str] = field(default_factory=list)
    model: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    tool_versions: dict[str, str] = field(default_factory=dict)
    processed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "status": self.status,
            "language": self.language,
            "language_confidence": self.language_confidence,
            "language_detector": self.language_detector,
            "language_allowed": self.language_allowed,
            "entities": self.entities,
            "signifiers": self.signifiers,
            "evidence": self.evidence,
            "decision": self.decision,
            "routing": self.routing,
            "would_drop": self.would_drop,
            "reason_codes": self.reason_codes,
            "matched_rules": self.matched_rules,
            "model": self.model,
            "settings": self.settings,
            "tool_versions": self.tool_versions,
            "processed_at": self.processed_at,
        }


def _text_of(record: Mapping[str, Any]) -> str:
    for key in ("text", "content", "description", "caption"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value
    content = record.get("content")
    if isinstance(content, Mapping):
        for key in ("text", "title", "description"):
            value = content.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return ""


def preprocess(
    record: Mapping[str, Any],
    *,
    settings: Stage0Settings,
    signifiers: SignifierList | None = None,
    extract: Callable[..., tuple[list[str], list[str], str]] | None = None,
    host: str | None = None,
    spacy_models: Mapping[str, str] | None = None,
) -> Stage0Outcome | None:
    """Run Stage 0. Returns None when preprocessing is disabled, so callers can skip cleanly."""
    if not settings.enabled:
        LOGGER.debug("stage0 disabled by settings; record left untouched")
        return None

    source_id = str(record.get("source_id") or record.get("source_url") or "")
    text = _text_of(record)
    LOGGER.debug(
        "stage0 start source_id=%s chars=%d ollama=%s filtering=%s model=%s",
        source_id,
        len(text),
        settings.ollama,
        settings.filtering,
        settings.model,
    )

    guess = detect_language(text, source_hint=str(record.get("language") or ""))
    outcome = Stage0Outcome(
        source_id=source_id,
        language=guess.code,
        language_confidence=round(float(guess.confidence), 3),
        language_detector=guess.detector,
        language_allowed=guess.code in PROCESSING_LANGUAGES,
        model=settings.model if settings.ollama else "",
        settings=settings.describe(),
        tool_versions={"language": guess.detector},
    )
    LOGGER.debug(
        "stage0 language source_id=%s code=%s confidence=%.3f uncertain=%s allowed=%s",
        source_id,
        guess.code,
        guess.confidence,
        guess.uncertain,
        outcome.language_allowed,
    )

    if len(text.strip()) < MIN_TEXT_CHARS:
        outcome.decision = "drop"
        outcome.reason_codes = [REASON_INSUFFICIENT_TEXT]
        LOGGER.debug("stage0 insufficient text source_id=%s chars=%d", source_id, len(text))
        return _settle(outcome, settings)

    if not outcome.language_allowed:
        if guess.uncertain or guess.code in ("", "und"):
            outcome.decision = "hold"
            outcome.reason_codes = [REASON_LANGUAGE_UNKNOWN]
        else:
            outcome.decision = "drop"
            outcome.reason_codes = [REASON_LANGUAGE_NOT_ALLOWED]
        LOGGER.debug(
            "stage0 language gate source_id=%s decision=%s codes=%s",
            source_id,
            outcome.decision,
            outcome.reason_codes,
        )
        return _settle(outcome, settings)

    entities, note = normalize_entities(text, guess.code, model_for=spacy_models)
    outcome.entities = entities
    if note:
        outcome.tool_versions["spacy"] = note
    LOGGER.debug("stage0 spacy source_id=%s entities=%d note=%s", source_id, len(entities), note)

    if not settings.ollama:
        LOGGER.debug("stage0 ollama disabled; no signifier evidence collected for %s", source_id)
        outcome.decision = "approved"
        outcome.matched_rules = ["language_only"]
        return _settle(outcome, settings)

    if signifiers is None:
        outcome.decision = "hold"
        outcome.reason_codes = ["signifier_list_missing"]
        LOGGER.warning("stage0 ollama enabled without a signifier list; holding %s", source_id)
        return _settle(outcome, settings)

    extractor = extract or _extract_signifiers
    LOGGER.debug(
        "stage0 asking %s about %d signifier surfaces", settings.model, len(signifiers.items)
    )
    found, evidence, error = extractor(
        text, signifiers, language=guess.code, model=settings.model, host=host
    )
    if error:
        outcome.decision = "hold"
        outcome.reason_codes = [error.split(":", 1)[0]]
        LOGGER.warning("stage0 model error source_id=%s error=%s", source_id, error)
        return _settle(outcome, settings)

    outcome.signifiers = found
    outcome.evidence = evidence
    outcome.decision = "approved" if found else "drop"
    outcome.reason_codes = [] if found else [REASON_NO_SIGNIFIER]
    outcome.matched_rules = [f"signifier:{item}" for item in found]
    LOGGER.debug(
        "stage0 model answer source_id=%s signifiers=%s evidence=%d",
        source_id,
        found,
        len(evidence),
    )
    return _settle(outcome, settings)


def _settle(outcome: Stage0Outcome, settings: Stage0Settings) -> Stage0Outcome:
    """Decide what actually happens: the decision, or a shadow recording of it."""
    if outcome.decision == "hold":
        outcome.routing = "hold"
        outcome.would_drop = False
    elif outcome.decision == "drop":
        if settings.filtering:
            outcome.routing = "rejected"
        else:
            outcome.routing = "approved"
            outcome.would_drop = True
    else:
        outcome.routing = "approved"
    LOGGER.debug(
        "stage0 settle source_id=%s decision=%s routing=%s would_drop=%s filtering=%s",
        outcome.source_id,
        outcome.decision,
        outcome.routing,
        outcome.would_drop,
        settings.filtering,
    )
    return outcome
