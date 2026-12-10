"""Opt-in local AI26 language, NER and signifier screening."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Mapping

import requests
import yaml

from ..prompt_library import load_prompt
from .contract import LanguageRecord, MentionRecord, Stage0Result, TopicRecord
from .entities import EntityRegistry
from .textnorm import normalize

MODEL = "gemma4:e2b"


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
    data = Path(path).read_bytes()
    book = yaml.safe_load(data)
    entries = [row for row in book["entries"] if row.get("kind") == "signifier"]
    if not entries:
        raise ValueError("empty signifier list")
    return entries, hashlib.sha256(data).hexdigest()


def screen(text: str, language: str, entries: list[dict]) -> tuple[list[TopicRecord], dict]:
    prompt = load_prompt("stage0.relevance")
    payload = json.dumps(
        {"language": language, "signifiers": entries, "source_text": text}, ensure_ascii=False
    )
    response = requests.post(
        "http://127.0.0.1:11434/api/chat",
        json={
            "model": MODEL,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [
                {"role": "system", "content": prompt.text},
                {"role": "user", "content": payload},
            ],
        },
        timeout=120,
        allow_redirects=False,
    )
    response.raise_for_status()
    result = json.loads(response.json()["message"]["content"])
    matches = result["matches"]
    if not isinstance(matches, list):
        raise ValueError("invalid matches")
    allowed = {row["label"] for row in entries}
    topics = {}
    for match in matches:
        label, evidence = match["signifier"], match["evidence"]
        if label not in allowed or not isinstance(evidence, str) or not evidence.strip() or evidence not in text:
            raise ValueError("invalid evidence")
        topics[label] = TopicRecord(topic_id=label, label=label, score=1.0, matched=[evidence])
    return list(topics.values()), {
        **prompt.provenance(),
        "rendered_prompt_sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "model": MODEL,
    }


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
            raise ValueError("AI26 only")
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
        result.tool_versions = dict(provenance, codebook_sha256=digest)
        result.matched_rules = [topic.topic_id for topic in result.topics]
        result.routing = "approved" if result.topics else "rejected"
        result.reason_codes = ["signifier_match" if result.topics else "no_signifier_match"]
    except Exception as exc:
        result.status = "error"
        result.routing = "hold"
        result.reason_codes = ["stage0_error", type(exc).__name__]
    return result
