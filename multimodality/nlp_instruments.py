"""Three external instruments, each of which must be able to say "I am not available" (#866).

ManifestoBERTa, Google Translate and NewsSentiment all live outside this environment. The temptation is to
write a thin wrapper that imports them and let the import error be the failure mode; the result is a pipeline
that either crashes on a host without torch or — worse — silently reports nothing and looks like a negative
finding.

So every adapter returns an explicit outcome with a reason, and the caller records the absence. A comparison
that could not be run is not a comparison that found no difference.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal, Sequence
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .topic_layers import ManifestoTopic

Status = Literal["ok", "unavailable", "empty", "error"]


@dataclass(frozen=True)
class Outcome:
    """What an instrument produced, or why it produced nothing."""

    status: Status
    reason: str = ""
    items: tuple[object, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def require(self) -> tuple[object, ...]:
        """Items, or an exception: for callers that must not proceed without the instrument."""
        if not self.ok:
            raise InstrumentUnavailable(f"{self.status}: {self.reason}")
        return self.items


class InstrumentUnavailable(RuntimeError):
    """The instrument could not run. Distinct from "it ran and found nothing"."""


# --------------------------------------------------------------------------------------------------
# ManifestoBERTa
# --------------------------------------------------------------------------------------------------


#: The published checkpoints, newest first. The 2024 release is the default because the 2023 one is a
#: different instrument and mixing them across a corpus would make the comparison meaningless.
MANIFESTO_MODELS = {
    "2024-sentence": "manifesto-project/manifestoberta-xlm-roberta-56policy-topics-sentence-2024-1-1",
    "2024-context": "manifesto-project/manifestoberta-xlm-roberta-56policy-topics-context-2024-1-1",
    "2023-sentence": "manifesto-project/manifestoberta-xlm-roberta-56policy-topics-sentence-2023-1-1",
}
DEFAULT_MANIFESTO_MODEL = MANIFESTO_MODELS["2024-sentence"]


class ManifestoClassifier:
    """A lazily loaded zero-shot policy-topic classifier.

    ``transformers`` is imported at construction, not at module import, so a host without it can still run
    every other stage. When it is missing, ``classify`` returns ``unavailable`` with the reason and the run
    records that the manifesto comparison did not happen.
    """

    def __init__(self, model: str = DEFAULT_MANIFESTO_MODEL, *, threshold: float = 0.5) -> None:
        self.model_name = model
        self.threshold = threshold
        self._pipeline = None
        self._load_error = ""

    def _load(self):
        if self._pipeline is not None or self._load_error:
            return self._pipeline
        try:
            from transformers import pipeline  # type: ignore[import-not-found]
        except Exception as exc:  # pragma: no cover - depends on the host
            self._load_error = f"transformers is not installed: {exc.__class__.__name__}"
            return None
        try:  # pragma: no cover - downloads a model
            self._pipeline = pipeline(
                "text-classification", model=self.model_name, top_k=5, truncation=True
            )
        except Exception as exc:  # pragma: no cover
            self._load_error = (
                f"model {self.model_name} could not be loaded: {exc.__class__.__name__}"
            )
        return self._pipeline

    def classify(self, text: str, *, evidence_ids: Sequence[str] = ()) -> Outcome:
        if not text.strip():
            return Outcome("empty", "no text to classify")
        pipe = self._load()
        if pipe is None:
            return Outcome("unavailable", self._load_error)
        try:  # pragma: no cover - needs the model
            raw = pipe(text[:512])
        except Exception as exc:  # pragma: no cover
            return Outcome("error", f"{exc.__class__.__name__}: {exc}"[:200])
        rows = raw[0] if raw and isinstance(raw[0], list) else raw
        topics = [
            ManifestoTopic(
                code=str(row.get("label", "")),
                label_en=str(row.get("label", "")),
                score=float(row.get("score", 0.0)),
                model=self.model_name,
                vocabulary_version="56policy-2024-1-1"
                if "2024" in self.model_name
                else "56policy-2023-1-1",
                evidence_ids=tuple(evidence_ids),
            )
            for row in rows or []
            if float(row.get("score", 0.0)) >= self.threshold
        ]
        if not topics:
            return Outcome("empty", "every code scored below the threshold")
        return Outcome("ok", "", tuple(topics))


# --------------------------------------------------------------------------------------------------
# Translation (Phase 0)
# --------------------------------------------------------------------------------------------------


class Translator:
    """Google Translate over the public endpoint, opt-in and quota-aware.

    The translation exists so that English-only instruments (NewsSentiment) can read Finnish material. It is
    therefore an *instrument adapter*, and its output is marked as translated: a sentiment computed on
    machine-translated text is not the same observation as one computed on the original, and the record has
    to say so.
    """

    ENDPOINT = "https://translate.googleapis.com/translate_a/single"

    def __init__(self, *, target: str = "en", enabled: bool = False, timeout: float = 10.0) -> None:
        self.target = target
        self.enabled = enabled
        self.timeout = timeout

    def translate(self, text: str) -> Outcome:
        if not text.strip():
            return Outcome("empty", "nothing to translate")
        if not self.enabled:
            return Outcome(
                "unavailable",
                "translation is disabled; enable it explicitly (the endpoint is an external service)",
            )
        query = urlencode(
            {"client": "gtx", "sl": "auto", "tl": self.target, "dt": "t", "q": text[:4000]}
        )
        try:  # pragma: no cover - network
            request = Request(f"{self.ENDPOINT}?{query}", headers={"User-Agent": "LaclauGPT/1.0"})
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # pragma: no cover
            return Outcome("error", f"{exc.__class__.__name__}: {exc}"[:200])
        segments = [row[0] for row in (payload[0] or []) if row and row[0]]
        translated = "".join(segments).strip()
        if not translated:
            return Outcome("empty", "the service returned no text")
        return Outcome("ok", "", (translated,))


# --------------------------------------------------------------------------------------------------
# NewsSentiment
# --------------------------------------------------------------------------------------------------


class NewsSentimentBaseline:
    """The NewsSentiment package (pypi ``NewsSentiment``), used as the English baseline.

    It is a *baseline*, not a truth: it reports one polarity for a text, and the project's unit is a
    sentiment about a target. The comparison against the LLM's targeted records is the point, and it is only
    meaningful if both are recorded with the text they read — hence ``text_used``.
    """

    def __init__(self) -> None:
        self._analyser = None
        self._load_error = ""

    def _load(self):
        if self._analyser is not None or self._load_error:
            return self._analyser
        try:
            from NewsSentiment import TargetSentimentAnalyzer  # type: ignore[import-not-found]
        except Exception as exc:
            self._load_error = f"NewsSentiment is not installed: {exc.__class__.__name__}"
            return None
        try:  # pragma: no cover - loads a model
            self._analyser = TargetSentimentAnalyzer()
        except Exception as exc:  # pragma: no cover
            self._load_error = f"analyser could not be constructed: {exc.__class__.__name__}"
        return self._analyser

    def analyse(self, text: str, *, target: str = "") -> Outcome:
        if not text.strip():
            return Outcome("empty", "no text")
        analyser = self._load()
        if analyser is None:
            return Outcome("unavailable", self._load_error)
        try:  # pragma: no cover - needs the model
            result = analyser.predict([(text, target or text)])[0]
        except Exception as exc:  # pragma: no cover
            return Outcome("error", f"{exc.__class__.__name__}: {exc}"[:200])
        return Outcome("ok", "", (result,))


# --------------------------------------------------------------------------------------------------
# Comparing the two sentiment sources
# --------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SentimentAgreement:
    """One target, two readings, and whether they agree."""

    target: str
    llm_polarity: str
    baseline_polarity: str
    agree: bool
    note: str = ""


def compare_sentiments(
    llm: Sequence[object], baseline: Sequence[object]
) -> tuple[list[SentimentAgreement], list[str]]:
    """Pair targeted LLM sentiments with baseline readings, and return what could not be paired.

    Pairing is by exact target string. Anything unmatched is returned as an unpaired note rather than
    guessed at, because a wrong pairing manufactures agreement.
    """
    by_target: dict[str, object] = {}
    for item in baseline:
        target = (
            str(getattr(item, "target", getattr(item, "target_id", "")) or "").strip().casefold()
        )
        if target:
            by_target[target] = item
    agreements: list[SentimentAgreement] = []
    unpaired: list[str] = []
    for item in llm:
        target = str(getattr(item, "target_id", "") or "").strip()
        key = target.casefold()
        other = by_target.pop(key, None)
        if other is None:
            unpaired.append(
                f"llm sentiment about {target or '(no target)'} has no baseline reading"
            )
            continue
        left = str(getattr(item, "polarity", "") or "")
        right = str(getattr(other, "polarity", getattr(other, "sentiment", "")) or "")
        agreements.append(
            SentimentAgreement(
                target=target, llm_polarity=left, baseline_polarity=right, agree=left == right
            )
        )
    unpaired.extend(f"baseline reading for {key} has no LLM counterpart" for key in by_target)
    return agreements, unpaired
