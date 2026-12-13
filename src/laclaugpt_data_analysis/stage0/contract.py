"""The Stage 0 record contract.

One namespaced block per record, carrying the evidence, the policy version and the decision, so that
a later policy change can re-evaluate without re-fetching and a human review can be audited. The
pydantic model is the schema CI checks; ``extra="forbid"`` is deliberate — a field that silently
appears in the store is a field nobody can query.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .policy import Decision

Routing = Literal["approved", "hold", "rejected"]
RunStatus = Literal["pending", "running", "completed", "error"]


class MentionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_id: str
    surface: str
    start: int
    end: int
    method: str
    score: float
    alternatives: list[tuple[str, float]] = Field(default_factory=list)
    resolved: bool = True
    native_label: str | None = None


class LanguageRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    confidence: float
    alternatives: list[tuple[str, float]] = Field(default_factory=list)
    detector: str = ""
    source_hint: str = ""
    mixed: bool = False
    uncertain: bool = False
    reasons: list[str] = Field(default_factory=list)


class TopicRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: str
    label: str
    score: float
    matched: list[str] = Field(default_factory=list)


class TranslationRecord(BaseModel):
    """A derived, offline gloss — never the source text, never a claim of full translation."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["off", "glossary", "no_glossary"] = "off"
    target_language: str = "en"
    gloss: str = ""
    matched_terms: list[str] = Field(default_factory=list)
    tokens_total: int = 0
    tokens_glossed: int = 0
    coverage: float = 0.0


class Stage0Config(BaseModel):
    """The project-scoped, versioned policy a Stage 0 run executes."""

    model_config = ConfigDict(extra="forbid")

    profile: Literal["baseline", "ai26_local"] = "baseline"
    signifier_codebook: str = "codebooks/public/ai26_v2.yaml"
    project_id: str = "ai26"
    mode: str = "topic_or_entity"
    policy_version: str = "stage0-v1"
    taxonomy_version: str = ""
    language_allow: list[str] = Field(default_factory=list)
    language_block: list[str] = Field(default_factory=list)
    language_threshold: float = 0.5
    allow_unknown_language: bool = True
    topic_threshold: float = 0.34
    entity_fuzzy: bool = False
    fuzzy_threshold: float = 88.0
    #: Offline glossary translation (#313). ``off`` means no translation step exists.
    translation_mode: Literal["off", "glossary"] = "off"
    translation_target: str = "en"
    translation_glossary: dict[str, dict[str, str]] = Field(default_factory=dict)


class Stage0Result(BaseModel):
    """What Stage 0 writes: evidence, decision and provenance in one namespaced block."""

    model_config = ConfigDict(extra="forbid")

    source_id: str
    project_id: str
    input_sha256: str
    status: RunStatus = "completed"
    language: LanguageRecord
    mentions: list[MentionRecord] = Field(default_factory=list)
    topics: list[TopicRecord] = Field(default_factory=list)
    features: dict[str, object] = Field(default_factory=dict)
    routing: Routing
    reason_codes: list[str] = Field(default_factory=list)
    matched_rules: list[str] = Field(default_factory=list)
    policy_version: str
    tool_versions: dict[str, str] = Field(default_factory=dict)
    review_history: list[dict[str, str]] = Field(default_factory=list)
    #: Derived offline gloss (#313); absent when the policy has no translation step.
    translation: TranslationRecord = Field(default_factory=TranslationRecord)
    processed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @classmethod
    def from_decision(cls, decision: Decision) -> "Stage0Result":
        """Adapt a policy decision onto an otherwise-empty result (tests and dry runs use this)."""
        return cls(
            source_id="",
            project_id="",
            input_sha256="",
            language=LanguageRecord(code="und", confidence=0.0),
            routing=decision.routing,  # type: ignore[arg-type]
            reason_codes=list(decision.reason_codes),
            matched_rules=list(decision.matched_rules),
            policy_version=decision.policy_version,
        )
