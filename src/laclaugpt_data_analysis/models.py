"""Storage-neutral analytical contracts.

Derived analysis objects may have their own IDs, but `source_url` remains the
cross-module identity anchor whenever an object is persisted independently.
When objects are nested inside CanonicalRecord the enclosing record supplies the
same identity path.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class Model(BaseModel):
    """Base Pydantic model for all analytical contracts — forbids extra fields."""
    model_config = ConfigDict(extra="forbid")


class Provenance(Model):
    """Provenance metadata — method, model versions, creation timestamp and arbitrary extras."""
    provenance_id: str = Field(default_factory=lambda: _id("prov"))
    method: str
    model: str | None = None
    model_version: str | None = None
    pipeline_version: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def adapt_cross_module_provenance(cls, value: Any) -> Any:
        """Normalize richer Collection provenance without discarding capture evidence.

        Collection owns capture provenance and therefore carries fields that are not
        first-class Analysis provenance attributes. Keep the Analysis model strict by
        moving those cross-module fields into ``metadata`` at validation time. This
        makes Collection -> Analysis handoffs forward-compatible while preserving the
        original values for audit/provenance use.
        """
        if not isinstance(value, dict):
            return value

        data = dict(value)
        captured_at = data.get("captured_at")
        method_hint = data.get("module") or data.get("collector") or data.get("stage")
        known = set(cls.model_fields)
        extras = {key: item for key, item in data.items() if key not in known}

        if extras:
            metadata = dict(data.get("metadata") or {})
            for key, item in extras.items():
                metadata.setdefault(key, item)
                data.pop(key, None)
            data["metadata"] = metadata

        if not data.get("method"):
            data["method"] = str(method_hint or "collection")
        if data.get("created_at") in (None, "") and captured_at not in (None, ""):
            data["created_at"] = captured_at
        return data

    @field_validator("created_at", mode="before")
    @classmethod
    def default_missing_legacy_timestamp(cls, value: Any) -> Any:
        """Treat explicit null/blank legacy timestamps like an omitted timestamp."""
        return datetime.now(UTC) if value in (None, "") else value


class Representation(Model):
    """Text/media representation of a source — text, language and provenance."""
    representation_id: str = Field(default_factory=lambda: _id("rep"))
    source_id: str
    source_url: str = ""
    representation_type: str = "text"
    text: str | None = None
    language: str | None = None
    provenance_id: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class EntityMention(Model):
    """Named-entity mention in a representation — surface form, offset and candidate type."""
    mention_id: str = Field(default_factory=lambda: _id("mention"))
    representation_id: str
    source_url: str = ""
    surface_form: str
    spacy_label: str | None = None
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)
    candidate_entity_type: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class NlpDocument(Model):
    """Full NLP-processed document — tokens, sentences, POS, dependencies and entity mentions."""
    representation_id: str
    source_url: str = ""
    tokens: list[str] = Field(default_factory=list)
    sentences: list[str] = Field(default_factory=list)
    lemmas: list[str] = Field(default_factory=list)
    pos: list[str] = Field(default_factory=list)
    dependencies: list[dict[str, Any]] = Field(default_factory=list)
    mentions: list[EntityMention] = Field(default_factory=list)
    language: str | None = None
    backend: str = ""
    model: str = ""
    provenance_id: str = ""


class EmbeddingResult(Model):
    """Vector embedding for an item — vector dimensions, model provenance."""
    item_id: str
    source_url: str = ""
    vector: list[float]
    model: str
    model_version: str = ""
    backend: str = ""
    dimensions: int = 0


class Topic(Model):
    """A topic in a topic model — canonical label, aliases and optional description."""
    topic_id: str = Field(default_factory=lambda: _id("topic"))
    canonical_label: str
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def label(self) -> str:
        """Stable display label used by graph/vector projections."""
        return self.canonical_label


class TopicAssignment(Model):
    """One topic assignment — which target got which topic with score and provenance."""
    target_id: str
    topic_id: str
    source_url: str = ""
    score: float | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    provenance_id: str = ""
    review_status: str = "model_proposed"


class TopicModelResult(Model):
    """Complete topic-model output — list of topics, their assignments and model metadata."""
    topics: list[Topic] = Field(default_factory=list)
    assignments: list[TopicAssignment] = Field(default_factory=list)
    method: str = ""
    model_info: dict[str, Any] = Field(default_factory=dict)
    provenance_id: str = ""


class ClassificationResult(Model):
    """One classification result — label, confidence and model provenance."""
    label: str
    source_url: str = ""
    confidence: float | None = Field(default=None, ge=0, le=1)
    task: str = ""
    model: str = ""
    model_version: str = ""
    backend: str = ""
    provenance_id: str = ""
