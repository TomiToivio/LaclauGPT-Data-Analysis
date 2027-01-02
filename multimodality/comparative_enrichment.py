"""Review-only typed supplement to Stage1NLP; no runtime wiring or network calls."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .stage1_description import Located
from .stage1_output import Strict


class ManifestoTopic(Located):
    category_id: str = Field(min_length=1)
    model_revision: str = Field(min_length=1)
    segment_id: str = Field(min_length=1)
    score: float = Field(ge=0, le=1)
    stage: Literal[0, 1]


class Topic(Located):
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    manifesto_ids: list[str] = Field(default_factory=list)
    candidate_ids: list[str] = Field(default_factory=list)


class SignifyingForm(Located):
    form: str = Field(min_length=1)
    kind: Literal["source_words", "nonverbal_description", "hashtag"]
    meaning: str = Field(min_length=1)
    candidate_ids: list[str] = Field(default_factory=list)


class Translation(Strict):
    segment_id: str
    source_language: Literal["fi"]
    text: str
    provider: Literal["google_cloud_translation"]
    model_revision: str
    original_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class SentimentComparison(Located):
    segment_id: str
    target_id: str
    speaker_id: str | None = None
    news_sentiment: Literal["positive", "negative", "neutral"] | None = None
    llm_sentiment: Literal["positive", "negative", "neutral", "mixed", "unknown"] | None = None
    alignment_verified: bool = False

    @property
    def agreement(self) -> str:
        if not self.alignment_verified or self.news_sentiment is None or self.llm_sentiment is None:
            return "not_comparable"
        if self.llm_sentiment in {"mixed", "unknown"}:
            return "not_comparable"
        return "agree" if self.news_sentiment == self.llm_sentiment else "disagree"


class ComparativeEnrichment(Strict):
    schema_version: Literal["stage1.enrichment/1"] = "stage1.enrichment/1"
    codebook_revision: str = Field(min_length=1)
    manifesto_topics: list[ManifestoTopic] = Field(default_factory=list)
    topics: list[Topic] = Field(default_factory=list)
    signifying_forms: list[SignifyingForm] = Field(default_factory=list)
    sentiment_comparisons: list[SentimentComparison] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_internal_links(self):
        rows = [
            *self.manifesto_topics,
            *self.topics,
            *self.signifying_forms,
            *self.sentiment_comparisons,
        ]
        if len({row.id for row in rows}) != len(rows):
            raise ValueError("duplicate annotation ID")
        known = {row.id for row in self.manifesto_topics}
        if any(not set(row.manifesto_ids) <= known for row in self.topics):
            raise ValueError("unknown Manifesto annotation")
        return self


def validate_enrichment(
    payload: dict,
    *,
    evidence_ids: set[str],
    approved_candidate_ids: set[str],
    target_ids: set[str],
    speaker_ids: set[str],
    segment_ids: set[str],
) -> ComparativeEnrichment:
    result = ComparativeEnrichment.model_validate(payload)
    for row in [
        *result.manifesto_topics,
        *result.topics,
        *result.signifying_forms,
        *result.sentiment_comparisons,
    ]:
        if not set(row.evidence_ids) <= evidence_ids:
            raise ValueError("unknown evidence")
    for row in [*result.topics, *result.signifying_forms]:
        if not set(row.candidate_ids) <= approved_candidate_ids:
            raise ValueError("unapproved candidate")
    for row in [*result.manifesto_topics, *result.sentiment_comparisons]:
        if row.segment_id not in segment_ids:
            raise ValueError("unknown segment")
    for row in result.sentiment_comparisons:
        if row.target_id not in target_ids:
            raise ValueError("unknown sentiment target")
        if row.speaker_id is not None and row.speaker_id not in speaker_ids:
            raise ValueError("unknown speaker")
    return result
