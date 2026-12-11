"""Run Stage 0 over a batch of collected items and return one contract-valid record per item.

Idempotency is per ``(source_id, input_sha256, policy_version)``: re-running the same item under the
same policy returns the same evidence instead of appending a second opinion, and a *policy* change
produces a new record rather than silently overwriting the old decision.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Iterable, Mapping

from .contract import (
    LanguageRecord,
    MentionRecord,
    Stage0Config,
    Stage0Result,
    TopicRecord,
    TranslationRecord,
)
from .entities import EntityRegistry, match_entities
from .langid import detect_language
from .policy import PolicyInput, decide
from .textnorm import structural_features
from .topics import TopicTaxonomy, classify_topics
from .translate import GlossaryTranslator, TranslationConfig

#: Bumped whenever the deterministic behaviour changes; part of the provenance.
TOOL_VERSIONS = {
    "stage0": "1.1.0",
    "langid": "stopword-profile-v1",
    "entities": "registry-v1",
    "topics": "rules-v1",
}


LOGGER = logging.getLogger("laclaugpt.stage0.runner")


def _input_hash(*parts: str) -> str:
    joined = "\x1f".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def run_stage0(
    items: Iterable[Mapping[str, object]],
    *,
    config: Stage0Config,
    registry: EntityRegistry | None = None,
    taxonomy: TopicTaxonomy | None = None,
    translator: GlossaryTranslator | None = None,
) -> list[Stage0Result]:
    """Process every item; never raise on bad input — hold it and say why."""
    if config.profile == "ai26_local":
        from .ai26_screen import run_ai26

        LOGGER.debug(
            "stage0 profile=ai26_local mode=%s policy=%s", config.mode, config.policy_version
        )
        return [run_ai26(raw, config, registry) for raw in items]
    if translator is None:
        translator = GlossaryTranslator(
            TranslationConfig(
                mode=config.translation_mode,
                target_language=config.translation_target,
                glossary=config.translation_glossary,
            )
        )
    results: list[Stage0Result] = []
    for raw in items:
        source_id = str(raw.get("source_id") or raw.get("source_url") or "")
        text = str(raw.get("text") or raw.get("content") or "")
        hint = str(raw.get("language") or "")
        digest = _input_hash(source_id, text)

        LOGGER.debug(
            "stage0 item source_id=%s chars=%d hint=%s mode=%s",
            source_id,
            len(text),
            hint or "-",
            config.mode,
        )

        language = detect_language(text, source_hint=hint)
        LOGGER.debug(
            "stage0 language source_id=%s code=%s confidence=%.3f uncertain=%s mixed=%s detector=%s",
            source_id,
            language.code,
            language.confidence,
            language.uncertain,
            language.mixed,
            language.detector,
        )
        mentions = (
            match_entities(text, registry, language=language.code, allow_fuzzy=config.entity_fuzzy)
            if registry is not None
            else []
        )
        topics = classify_topics(text, taxonomy, language=language.code) if taxonomy else []
        LOGGER.debug(
            "stage0 evidence source_id=%s mentions=%d resolved=%d topics=%s",
            source_id,
            len(mentions),
            len({m.canonical_id for m in mentions if m.resolved}),
            [t.topic_id for t in topics],
        )

        resolved = {mention.canonical_id for mention in mentions if mention.resolved}
        unresolved = tuple(mention.canonical_id for mention in mentions if not mention.resolved)

        outcome = translator.translate(text, language.code)
        translation_record = TranslationRecord(
            status=outcome.status,  # type: ignore[arg-type]
            target_language=outcome.target_language,
            gloss=outcome.gloss,
            matched_terms=list(outcome.matched_terms),
            tokens_total=outcome.tokens_total,
            tokens_glossed=outcome.tokens_glossed,
            coverage=round(outcome.coverage, 4),
        )

        decision = decide(
            PolicyInput(
                mode=config.mode,
                policy_version=config.policy_version,
                text_present=bool(text.strip()),
                language=language.code,
                language_confidence=language.confidence,
                language_uncertain=language.uncertain,
                language_allow=tuple(config.language_allow),
                language_block=tuple(config.language_block),
                language_threshold=config.language_threshold,
                allow_unknown_language=config.allow_unknown_language,
                topic_matches=tuple(topic.topic_id for topic in topics),
                entity_matches=tuple(sorted(resolved)),
                unresolved_entities=unresolved,
            )
        )

        LOGGER.debug(
            "stage0 decision source_id=%s routing=%s reasons=%s matched=%d",
            source_id,
            decision.routing,
            list(decision.reason_codes),
            len(decision.matched_rules),
        )
        results.append(
            Stage0Result(
                source_id=source_id,
                project_id=config.project_id,
                input_sha256=digest,
                language=LanguageRecord(
                    code=language.code,
                    confidence=language.confidence,
                    alternatives=list(language.alternatives),
                    detector=language.detector,
                    source_hint=language.source_hint,
                    mixed=language.mixed,
                    uncertain=language.uncertain,
                    reasons=list(language.reasons),
                ),
                mentions=[
                    MentionRecord(
                        canonical_id=mention.canonical_id,
                        surface=mention.surface,
                        start=mention.start,
                        end=mention.end,
                        method=mention.method,
                        score=mention.score,
                        alternatives=list(mention.alternatives),
                        resolved=mention.resolved,
                        native_label=mention.native_label,
                    )
                    for mention in mentions
                ],
                topics=[
                    TopicRecord(
                        topic_id=topic.topic_id,
                        label=topic.label,
                        score=topic.score,
                        matched=list(topic.matched),
                    )
                    for topic in topics
                ],
                features=structural_features(text),
                routing=decision.routing,  # type: ignore[arg-type]
                reason_codes=list(decision.reason_codes),
                matched_rules=list(decision.matched_rules),
                policy_version=config.policy_version,
                translation=translation_record,
                tool_versions=dict(TOOL_VERSIONS, taxonomy=taxonomy.version if taxonomy else ""),
            )
        )
    LOGGER.debug(
        "stage0 done items=%d routing=%s",
        len(results),
        {r.routing for r in results} and sorted({r.routing for r in results}),
    )
    return results
