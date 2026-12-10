"""Opt-in local AI26 language, NER and signifier screening.

Reliability contract (#857). Every rule here came from the Laskin shadow run, where 5 of 23 records failed and
the reason code said only ``KeyError``:

* **Failures are classified, not just caught.** Unparseable model output, model output of the wrong shape,
  evidence that is not in the text, a transport failure and a broken configuration are five different things.
  Collapsing them into the exception class made a shadow evaluation unable to measure its own reliability.
* **Model-output failures are retried once.** They were transient in the measured run: both re-ran successfully.
* **The endpoint is loopback-only and configurable.** Laskin serves Ollama on 11500 while the code said 11434, so
  a hardcoded port turned a deployment difference into a mystery. A non-loopback endpoint is refused rather than
  silently used, so corpus text cannot leave the host by typo.
* **Boilerplate is stripped before screening, with an offset map back to the original.** Evidence stays checkable
  against the source; if the map cannot be built honestly, the record is held rather than rejected.
* **Length and truncation are recorded.** A capped input is visible in the evidence, and partial input never
  becomes a silent rejection.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlsplit

import requests
import yaml

from ..prompt_library import load_prompt
from .contract import LanguageRecord, MentionRecord, Stage0Result, TopicRecord
from .entities import EntityRegistry
from .textnorm import normalize

MODEL = "gemma4:e2b"

#: Where the local Ollama listens. Overridable because a deployment may serve it on another port; the value is
#: validated as loopback so a typo cannot ship restricted text to a remote host.
ENDPOINT_ENV = "LACLAUGPT_STAGE0_OLLAMA_URL"
DEFAULT_ENDPOINT = "http://127.0.0.1:11434"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})

#: Inputs longer than this are screened as a prefix, and the record says so.
MAX_SCREENED_CHARS = 6000

#: Measurements that belong in ``features`` rather than in ``tool_versions``.
_MEASUREMENTS = (
    "original_length",
    "screened_length",
    "truncated",
    "response_length",
    "finish_reason",
    "attempts",
    "evidence_spans",
)


class ScreeningError(Exception):
    """A screening failure that must route the record to hold."""

    code = "screening_error"


class Stage0ConfigError(ScreeningError):
    """The gate is misconfigured. Never retried: a retry cannot fix a wrong endpoint or a missing codebook."""

    code = "config_error"


class TransportFailure(ScreeningError):
    """The model did not answer."""

    code = "transport_error"


class ModelResponseError(ScreeningError):
    """The model answered with something that is not JSON at all."""

    code = "model_response_unparseable"


class ModelSchemaError(ScreeningError):
    """The model answered with JSON of the wrong shape."""

    code = "model_schema_invalid"


class EvidenceMismatch(ScreeningError):
    """The model cited evidence that does not occur in the text it was given."""

    code = "evidence_not_in_text"


_RETRYABLE = (TransportFailure, ModelResponseError, ModelSchemaError, EvidenceMismatch)

_SCRIPT_BLOCK = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<[^>]+>")
_SPACE_RUN = re.compile(r"\s+")


def source_text(raw: Mapping[str, object]) -> str:
    content = raw.get("content")
    nested = content if isinstance(content, Mapping) else {}
    for value in (
        raw.get("source_text"),
        raw.get("text"),
        nested.get("text"),
        content,
        raw.get("video_description"),
        raw.get("description"),
        nested.get("description"),
        raw.get("caption"),
    ):
        if isinstance(value, str) and value.strip():
            return value
    return ""


@lru_cache(maxsize=1)
def language_detector():
    from lingua import LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_all_languages().with_low_accuracy_mode().build()


def identify(text: str) -> LanguageRecord:
    if sum(c.isalpha() for c in text) < 12:
        return LanguageRecord(code="und", confidence=0, uncertain=True)
    scores = language_detector().compute_language_confidence_values(text)
    if not scores:
        return LanguageRecord(code="und", confidence=0, uncertain=True)
    ranked = [(s.language.iso_code_639_1.name.lower(), s.value) for s in scores[:3]]
    code, score = ranked[0]
    uncertain = score < 0.6 or (len(ranked) > 1 and score - ranked[1][1] < 0.15)
    return LanguageRecord(
        code=code, confidence=score, alternatives=ranked, detector="lingua", uncertain=uncertain
    )


@lru_cache(maxsize=2)
def ner_model(language: str):
    import spacy

    return spacy.load({"en": "en_core_web_sm", "fi": "fi_core_news_sm"}[language])


def extract_entities(
    text: str, language: str, registry: EntityRegistry | None
) -> list[MentionRecord]:
    mentions = []
    for ent in ner_model(language)(text).ents:
        folded = normalize(ent.text)
        candidates = [
            entity
            for entity in (registry.entities if registry else ())
            if folded in {normalize(form) for form in entity.all_forms()}
            and (not entity.languages or language in entity.languages)
        ]
        ids = sorted({entity.canonical_id for entity in candidates})
        mentions.append(
            MentionRecord(
                canonical_id=ids[0] if len(ids) == 1 else "",
                surface=ent.text,
                native_label=ent.label_,
                start=ent.start_char,
                end=ent.end_char,
                method="spacy_alias" if len(ids) == 1 else "spacy_unresolved",
                score=1.0 if len(ids) == 1 else 0.0,
                alternatives=[(key, 1.0) for key in ids] if len(ids) > 1 else [],
                resolved=len(ids) == 1,
                label=str(getattr(ent, "label_", "") or ""),
            )
        )
    return mentions


def load_signifiers(path: str) -> tuple[list[dict], str]:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise Stage0ConfigError(f"signifier codebook unreadable: {exc}") from exc
    book = yaml.safe_load(data)
    if not isinstance(book, dict) or not isinstance(book.get("entries"), list):
        raise Stage0ConfigError("signifier codebook has no 'entries' list")
    entries = [row for row in book["entries"] if isinstance(row, dict) and row.get("kind") == "signifier"]
    if not entries:
        raise Stage0ConfigError("empty signifier list")
    return entries, hashlib.sha256(data).hexdigest()


def ollama_chat_url() -> str:
    """The chat endpoint, validated as loopback.

    A configuration error here is loud on purpose: the alternative is a silent POST of restricted corpus text to
    whatever host a typo names.
    """
    raw = (os.environ.get(ENDPOINT_ENV) or DEFAULT_ENDPOINT).strip()
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise Stage0ConfigError(f"{ENDPOINT_ENV} is not an http(s) URL: {raw!r}")
    if parts.hostname not in LOOPBACK_HOSTS:
        raise Stage0ConfigError(
            f"{ENDPOINT_ENV} must be loopback (127.0.0.1, ::1, localhost); refusing {parts.hostname!r}"
        )
    return raw.rstrip("/") + "/api/chat"


def strip_boilerplate(text: str) -> tuple[str, list[int]]:
    """Return screenable text plus a per-character map back into the original.

    ``mapping[i]`` is the index in ``text`` that ``screened[i]`` came from, so evidence quoted by the model can
    be reported at its original offsets. Whitespace is collapsed, which is why this is a list and not an
    arithmetic transform.
    """
    keep = [True] * len(text)
    for match in _SCRIPT_BLOCK.finditer(text):
        for index in range(match.start(), match.end()):
            keep[index] = False
    for match in _TAG.finditer(text):
        for index in range(match.start(), match.end()):
            keep[index] = False

    screened: list[str] = []
    mapping: list[int] = []
    in_space = False
    for index, char in enumerate(text):
        if not keep[index]:
            continue
        if char.isspace():
            if in_space or not screened:
                in_space = True
                continue
            screened.append(" ")
            mapping.append(index)
            in_space = True
            continue
        in_space = False
        screened.append(char)
        mapping.append(index)

    while screened and screened[-1] == " ":
        screened.pop()
        mapping.pop()
    return "".join(screened), mapping


def evidence_offsets(evidence: str, screened: str, mapping: list[int], original: str) -> tuple[int, int]:
    """Map a model-quoted span to original offsets, or raise if that cannot be done honestly."""
    start = screened.find(evidence)
    if start < 0:
        raise EvidenceMismatch("evidence not found in screened text")
    end = start + len(evidence)
    if end > len(mapping) or start >= len(mapping):
        raise EvidenceMismatch("evidence runs past the screened text")
    original_start = mapping[start]
    original_end = mapping[end - 1] + 1
    # The mapped span must still contain what it claims. Whitespace normalisation is the only licensed
    # difference; anything else means the map is wrong and the offsets would be fabricated.
    window = _SPACE_RUN.sub(" ", original[original_start:original_end]).strip()
    if _SPACE_RUN.sub(" ", evidence).strip() not in window:
        raise EvidenceMismatch("mapped span does not contain the evidence")
    return original_start, original_end


def _post(endpoint: str, prompt_text: str, payload: str) -> tuple[str, int, str]:
    """POST once and return (content, response_length, finish_reason)."""
    try:
        response = requests.post(
            endpoint,
            json={
                "model": MODEL,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
                "messages": [
                    {"role": "system", "content": prompt_text},
                    {"role": "user", "content": payload},
                ],
            },
            timeout=120,
            allow_redirects=False,
        )
        response.raise_for_status()
    except requests.RequestException as exc:  # refused, timeout, 4xx/5xx
        raise TransportFailure(f"{type(exc).__name__}: {exc}") from exc

    try:
        body = response.json()
    except ValueError as exc:
        raise ModelResponseError("response body is not JSON") from exc
    message = body.get("message") if isinstance(body, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise ModelResponseError("response carried no message content")
    finish = str(body.get("done_reason") or body.get("finish_reason") or "")
    return content, len(content), finish


def _parse_matches(
    content: str, entries: list[dict], screened: str, mapping: list[int], original: str
) -> tuple[list[TopicRecord], list[dict[str, Any]]]:
    try:
        result = json.loads(content)
    except ValueError as exc:
        raise ModelResponseError("message content is not JSON") from exc
    if not isinstance(result, dict):
        raise ModelSchemaError("model JSON is not an object")
    matches = result.get("matches")
    if matches is None:
        raise ModelSchemaError("model JSON has no 'matches'")
    if not isinstance(matches, list):
        raise ModelSchemaError("'matches' is not a list")

    allowed = {row["label"] for row in entries}
    topics: dict[str, TopicRecord] = {}
    spans: list[dict[str, Any]] = []
    for match in matches:
        if not isinstance(match, dict):
            raise ModelSchemaError("match is not an object")
        label = match.get("signifier")
        evidence = match.get("evidence")
        if not isinstance(label, str) or label not in allowed:
            raise ModelSchemaError(f"unknown signifier {label!r}")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ModelSchemaError("match has no evidence")
        start, end = evidence_offsets(evidence, screened, mapping, original)
        spans.append({"label": label, "start": start, "end": end})
        if label not in topics:
            topics[label] = TopicRecord(topic_id=label, label=label, score=1.0, matched=[evidence])
    return list(topics.values()), spans


def screen(
    text: str, language: str, entries: list[dict], *, max_chars: int = MAX_SCREENED_CHARS
) -> tuple[list[TopicRecord], dict[str, Any]]:
    """Screen one text; return topics plus provenance, including what was screened and what was retried.

    The two-tuple shape is kept deliberately: callers and tests depend on it, so the extra facts are keys in the
    provenance mapping rather than a third return value.
    """
    prompt = load_prompt("stage0.relevance")
    endpoint = ollama_chat_url()

    original_length = len(text)
    screened, mapping = strip_boilerplate(text)
    truncated = len(screened) > max_chars
    if truncated:
        screened = screened[:max_chars]
        mapping = mapping[:max_chars]

    payload = json.dumps(
        {"language": language, "signifiers": entries, "source_text": screened}, ensure_ascii=False
    )

    attempts = 0
    last_error: ScreeningError | None = None
    topics: list[TopicRecord] = []
    spans: list[dict[str, Any]] = []
    response_length = 0
    finish_reason = ""
    while attempts < 2:
        attempts += 1
        try:
            content, response_length, finish_reason = _post(endpoint, prompt.text, payload)
            topics, spans = _parse_matches(content, entries, screened, mapping, text)
            last_error = None
            break
        except _RETRYABLE as exc:  # exactly one retry: both measured failures were transient
            last_error = exc
            continue

    if last_error is not None:
        raise last_error

    provenance: dict[str, Any] = {
        **prompt.provenance(),
        "rendered_prompt_sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "model": MODEL,
        "endpoint": endpoint,
        "codebook_size": len(entries),
        "original_length": original_length,
        "screened_length": len(screened),
        "truncated": truncated,
        "response_length": response_length,
        "finish_reason": finish_reason,
        "attempts": attempts,
        "evidence_spans": spans,
    }
    return topics, provenance


def run_ai26(raw, config, registry=None) -> Stage0Result:
    text = source_text(raw)
    source_id = str(raw.get("source_id") or raw.get("source_url") or "")
    result = Stage0Result(
        source_id=source_id,
        project_id=config.project_id,
        input_sha256=hashlib.sha256(text.encode()).hexdigest(),
        policy_version=config.policy_version,
        language=LanguageRecord(code="und", confidence=0),
        routing="hold",
    )
    try:
        if config.project_id != "ai26":
            raise Stage0ConfigError("AI26 only")

        # No text is a hold, never a rejection. The record may still be collectable elsewhere (a video whose
        # transcript has not arrived), and calling it non-relevant would be a claim the evidence cannot support.
        if not text.strip():
            result.reason_codes = ["text_unavailable"]
            return result

        result.language = identify(text)
        if result.language.uncertain:
            result.reason_codes = ["language_uncertain"]
            return result
        if result.language.code not in ("en", "fi"):
            result.routing = "rejected"
            result.reason_codes = ["language_not_allowed"]
            return result

        result.mentions = extract_entities(text, result.language.code, registry)
        entries, digest = load_signifiers(config.signifier_codebook)
        result.topics, provenance = screen(text, result.language.code, entries)

        result.tool_versions = {
            key: str(value) for key, value in provenance.items() if key not in _MEASUREMENTS
        }
        result.tool_versions["codebook_sha256"] = digest
        result.features = {key: provenance[key] for key in _MEASUREMENTS if key in provenance}
        result.matched_rules = [topic.topic_id for topic in result.topics]
        result.routing = "approved" if result.topics else "rejected"
        result.reason_codes = ["signifier_match" if result.topics else "no_signifier_match"]
    except ScreeningError as exc:
        result.status = "error"
        result.routing = "hold"
        result.reason_codes = ["stage0_error", exc.code]
    except Exception as exc:  # noqa: BLE001 - anything unclassified still fails closed
        result.status = "error"
        result.routing = "hold"
        result.reason_codes = ["stage0_error", type(exc).__name__]
    return result
