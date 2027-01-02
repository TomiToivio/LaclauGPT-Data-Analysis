"""Canonical cross-module LaclauGPT record used by Data Analysis.

Analysis enriches the Collection record without replacing source identity or deleting
raw/intermediate evidence. The four-layer contract preserves: exact raw capture,
intermediate stage outputs, current structured analysis and a human-readable researcher
summary. Legacy dataframe fields are deterministic projections of this record.
"""

from __future__ import annotations

import email.utils
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from .models import (
    ClassificationResult,
    EmbeddingResult,
    EntityMention,
    Model,
    Provenance,
    Representation,
    Topic,
    TopicAssignment,
)

SCHEMA_VERSION = "1.2.0"
#: The review vocabulary a researcher uses on a coded object (paper §3.4, operation 6).
#:
#: * ``PROVISIONAL`` — the default for everything a model proposes. A proposal is not a finding until a
#:   human validates it, so no coded object is ever stored as accepted by the pipeline itself.
#: * ``ACCEPTED`` / ``REJECTED`` — a researcher's decision about that object, recorded on it.
#: * ``REVISED`` — kept by the researcher but changed; the change is a new object, not an edit in place.
#: * ``CANONICAL`` — the version downstream analysis should use.
#: * ``SUPERSEDED`` — replaced by a later object; kept so the disagreement and its history survive rather
#:   than being overwritten.
#: A review status records a decision, not the researcher's reasoning or a complete audit trail.
ReviewStatus = Literal["PROVISIONAL", "ACCEPTED", "REJECTED", "REVISED", "CANONICAL", "SUPERSEDED"]


class RawCaptureSection(Model):
    """First layer of the four-layer record: exact raw capture from the collector.

    Holds a reference, payload, checksum and optional metadata for whatever
    the collector fetched — text, JSON feed entry, or a binary blob.  The
    ``preserved`` property is a quick guard that downstream code uses to skip
    records whose raw data arrived empty.
    """

    ref: str | None = None
    payload: Any | None = None
    checksum: str | None = None
    content_type: str | None = None
    captured_at: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def preserved(self) -> bool:
        return bool(self.ref) or self.payload is not None


class IntermediateSection(Model):
    """Lossless stage outputs. Later stages append/replace named stage slots, not history."""

    asr: list[dict[str, Any]] = Field(default_factory=list)
    ocr: list[dict[str, Any]] = Field(default_factory=list)
    frames: list[dict[str, Any]] = Field(default_factory=list)
    frame_analysis: list[dict[str, Any]] = Field(default_factory=list)
    translations: list[dict[str, Any]] = Field(default_factory=list)
    stage_outputs: dict[str, Any] = Field(default_factory=dict)


class HumanReadableSection(Model):
    """Fourth layer of the four-layer record: deterministic human-readable summary.

    Populated at the end of a pipeline run.  The ``markdown`` field carries
    formatted text, ``summary`` is a prose overview, and ``sections`` is an
    arbitrary dict keyed by section name for plugin authors who want to insert
    structured sub-sections into the report without parsing it.
    """

    summary: str = ""
    markdown: str = ""
    generated_at: str | None = None
    generator: str = "laclaugpt-data-analysis"
    sections: dict[str, str] = Field(default_factory=dict)


class MediaReference(Model):
    """A media object referenced by content — image, video, or audio file.

    Carries a kind label (``"image"``, ``"video"``, etc.), a MIME type hint,
    an external URL or local path, and optional provenance metadata.  The
    frame and transcript layers reference objects via their ``id`` field rather
    than duplicating the full reference.
    """

    kind: str = ""
    media_type: str = ""
    ref: str = ""
    url: str = ""
    media_index: int = 0
    local_ref: str | None = None
    object_ref: str | None = None
    checksum: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Transcript(Model):
    """A single transcript segment — e.g. one Whisper or ASR chunk for a video."""

    id: str
    text: str
    language: str | None = None
    translated_text: str | None = None
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    provider: str | None = None
    provenance_id: str = ""


class OcrObservation(Model):
    """One OCR-detected text region on a video frame, with bounding box and confidence."""

    id: str
    text: str
    frame_ref: str | None = None
    timestamp_seconds: float | None = Field(default=None, ge=0)
    bbox: tuple[float, float, float, float] | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    provenance_id: str = ""


class FrameReference(Model):
    """One video frame with its timestamp, optional media reference and a human label."""

    id: str
    timestamp_seconds: float = Field(ge=0)
    media_ref: str | None = None
    description: str | None = None
    provenance_id: str = ""


class SourceLocation(Model):
    """Factual location metadata provided directly by the source.

    Mirrors the Collection contract: these are source-provided place names and
    coordinates with their provenance. Geocoder-, model- or researcher-inferred
    locations belong to downstream analysis and must never be written here as if
    they were source truth.
    """

    name: str = ""
    country: str = ""
    region: str = ""
    locality: str = ""
    latitude: float | None = None
    longitude: float | None = None
    source_field: str = ""


class SourceSection(Model):
    """Provenance fields for the original source: platform, author, collection metadata."""
    platform: str = ""
    source_type: str = ""
    author: str = ""
    author_fullname: str = ""
    created_at: datetime | None = None
    collected_at: datetime | None = None
    collector: str = ""
    collection_method: str = ""
    language: str = ""
    country: str = ""
    locations: list[SourceLocation] = Field(default_factory=list)
    parent_source_url: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
    raw_ref: str | None = None
    #: Producer fields this model does not declare, preserved verbatim (issue #352).
    #:
    #: The Collection contract publishes ``source`` as an open object, so a producer may add
    #: provenance here (backfill tracking, for instance) without a schema change on either
    #: side. Rejecting those keys made a record valid by the contract and unloadable by the
    #: code; keeping them here preserves the strictness of the declared fields and loses
    #: nothing. ``extensions`` is deliberately last and empty by default, so a record
    #: without undeclared keys is byte-identical to what it was.
    extensions: dict[str, Any] = Field(default_factory=dict)

    @field_validator("created_at", "collected_at", mode="before")
    @classmethod
    def parse_feed_timestamp(cls, value: Any) -> Any:
        """Accept the timestamp formats that collectors actually store.

        RSS/Atom feeds publish RFC 2822 dates ("Wed, 16 Sep 2026 00:34:03 GMT"),
        so a strict ISO-only parse rejects a real share of the collected corpus.
        Unknown or malformed values are preserved in ``raw_metadata`` by the
        caller; here they degrade to ``None`` rather than failing the record.
        """
        if value in (None, "") or isinstance(value, datetime):
            return value
        text = str(value).strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            pass
        # RFC 2822 / RFC 1123, as emitted by most feed readers.
        try:
            return email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None


class ContentSection(Model):
    """Third layer of the four-layer record: the actual content — text, transcripts, frames, media."""

    text: str = ""
    title: str | None = None
    language: str | None = None
    translated_text: str | None = None
    transcripts: list[Transcript] = Field(default_factory=list)
    ocr: list[OcrObservation] = Field(default_factory=list)
    frames: list[FrameReference] = Field(default_factory=list)
    media_references: list[MediaReference] = Field(default_factory=list)
    file_references: list[str] = Field(default_factory=list)


class Evidence(Model):
    """One piece of evidence attached to a coded object — quote, URL, or frame reference."""

    evidence_id: str
    kind: str
    source_url: str
    representation_id: str | None = None
    ref: str | None = None
    quote: str | None = None
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)
    timestamp_seconds: float | None = Field(default=None, ge=0)
    provenance_id: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class Entity(Model):
    """One identified entity (person, organisation, place) with labels, aliases and evidence."""

    entity_id: str
    label: str
    entity_type: str | None = None
    aliases: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    provenance_id: str = ""
    review_status: ReviewStatus = "PROVISIONAL"


class DiscourseObject(Model):
    """A generic discourse unit — term, theme, sentiment, stance, formation or signifier.

    This is the catch-all model for anything a discourse-analysis stage proposes
    about the content: themes, demands, signifiers, floating signifiers, nodal
    points, empty signifier candidates, etc.  Each one carries its own evidence,
    confidence and review status.
    """

    object_id: str
    label: str
    kind: str
    description: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty: str | None = None
    provenance_id: str = ""
    review_status: ReviewStatus = "PROVISIONAL"
    metadata: dict[str, Any] = Field(default_factory=dict)


class Relation(Model):
    """A directed relation between two coded objects with a type label and evidence."""

    relation_id: str
    relation_type: str
    source_ref: str
    target_ref: str
    evidence_ids: list[str] = Field(default_factory=list)
    provenance_id: str = ""
    review_status: ReviewStatus = "PROVISIONAL"


class RelationChain(Model):
    """Explicit ordered chain for equivalence/difference without inferring one from co-occurrence."""

    chain_id: str
    chain_type: Literal["equivalence", "difference"]
    member_refs: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    provenance_id: str = ""
    review_status: ReviewStatus = "PROVISIONAL"
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalysisSection(Model):
    """Discourse analysis results: entities, themes, relations, populist indices and legacy codes."""
    status: str = "collection-only"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    summary: str | None = None
    representations: list[Representation] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    entity_mentions: list[EntityMention] = Field(default_factory=list)
    topics: list[Topic] = Field(default_factory=list)
    topic_assignments: list[TopicAssignment] = Field(default_factory=list)
    themes: list[DiscourseObject] = Field(default_factory=list)
    classifications: list[ClassificationResult] = Field(default_factory=list)
    embeddings: list[EmbeddingResult] = Field(default_factory=list)
    formations: list[DiscourseObject] = Field(default_factory=list)
    # The demand is the unit of *On Populist Reason*: a request addressed to someone, which either
    # stays isolated or enters an equivalential chain. It was proposed by the discourse stage
    # (`DiscourseProposal.demands`) and silently dropped by every projection until #918. Note what
    # this field does NOT carry: the democratic/popular distinction and the satisfaction status.
    # No stage produces them yet -- `Candidate.kind` has the single value "demand" -- and an
    # always-empty field would read downstream as "not yet classified" when the truth is "never
    # asked". Adding them needs a Stage 2 contract change, not a projection.
    demands: list[DiscourseObject] = Field(default_factory=list)
    signifiers: list[DiscourseObject] = Field(default_factory=list)
    nodal_points: list[DiscourseObject] = Field(default_factory=list)
    floating_signifiers: list[DiscourseObject] = Field(default_factory=list)
    empty_signifier_candidates: list[DiscourseObject] = Field(default_factory=list)
    imaginaries: list[DiscourseObject] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    equivalence_chains: list[RelationChain] = Field(default_factory=list)
    difference_chains: list[RelationChain] = Field(default_factory=list)
    antagonisms: list[Relation] = Field(default_factory=list)
    actor_entity_relations: list[Relation] = Field(default_factory=list)
    # Phase 1 codes *collective subjects* (codebook `collective_subjects`), not a
    # us/them pair: the codebook has no `them` entry and the pipeline never wrote
    # one, while exporting the pair made half a relation look complete (#452).
    # The antagonistic pole is carried by `antagonisms`, whose target_ref is the
    # opposed subject when the source says so.
    collective_subjects: list[DiscourseObject] = Field(default_factory=list)
    # Legacy: `us` was written from the same collective subjects and `them` was
    # never produced. Both are retained so historical records still load and
    # project; new records do not write them.
    us: list[DiscourseObject] = Field(default_factory=list)
    them: list[DiscourseObject] = Field(default_factory=list)
    frontier: list[DiscourseObject] = Field(default_factory=list)
    affects: list[DiscourseObject] = Field(default_factory=list)
    sentiments: list[DiscourseObject] = Field(default_factory=list)
    stances: list[DiscourseObject] = Field(default_factory=list)
    formula_of_populism: dict[str, Any] | None = None
    uncertainty: list[str] = Field(default_factory=list)
    abstentions: list[str] = Field(default_factory=list)
    codebook_refs: list[str] = Field(default_factory=list)
    memory_refs: list[str] = Field(default_factory=list)
    model_runs: list[dict[str, Any]] = Field(default_factory=list)
    # Collision-safe namespace for arbitrary analysis plugins. Existing common
    # fields above remain available for stable interoperability and legacy code.
    plugin_results: dict[str, dict[str, Any]] = Field(default_factory=dict)
    plugin_failures: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ReviewSection(Model):
    """Final layer of the four-layer record: researcher review and corrections."""

    status: ReviewStatus | None = None
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    note: str | None = None
    corrections: dict[str, Any] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)
    rerun_requests: list[str] = Field(default_factory=list)


class CanonicalRecord(Model):
    """Four-layer LaclauGPT record: raw capture, source provenance, analysis, and research review."""
    schema_version: str = SCHEMA_VERSION
    source_url: str
    source_native_ids: dict[str, str] = Field(default_factory=dict)
    raw_capture: RawCaptureSection = Field(default_factory=RawCaptureSection)
    source: SourceSection = Field(default_factory=SourceSection)
    content: ContentSection = Field(default_factory=ContentSection)
    intermediate: IntermediateSection = Field(default_factory=IntermediateSection)
    evidence: list[Evidence] = Field(default_factory=list)
    analysis: AnalysisSection = Field(default_factory=AnalysisSection)
    human_readable: HumanReadableSection = Field(default_factory=HumanReadableSection)
    provenance: list[Provenance] = Field(default_factory=list)
    review: ReviewSection = Field(default_factory=ReviewSection)
    legacy: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def preserve_retired_discourses(cls, value: Any) -> Any:
        if not isinstance(value, dict) or not isinstance(value.get("analysis"), dict):
            return value
        if "discourses" not in value["analysis"]:
            return value
        analysis = dict(value["analysis"])
        retired = analysis.pop("discourses")
        result = {**value, "analysis": analysis}
        if retired:
            legacy = dict(value.get("legacy") or {})
            if "analysis.discourses" in legacy and legacy["analysis.discourses"] != retired:
                raise ValueError("conflicting archived analysis.discourses")
            result["legacy"] = {**legacy, "analysis.discourses": retired}
        return result

    @field_validator("source_url")
    @classmethod
    def require_source_identity(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("source_url is the canonical source identity and may not be empty")
        return value

    @model_validator(mode="after")
    def content_language_follows_source_language(self) -> CanonicalRecord:
        """A stored text is in the source language unless the record says it is a translation.

        ``source.language`` and ``content.language`` describe the same text, so a blank content
        language beside a known source language is a dropped fact, not a missing one (#816:
        24.7 % of AI26 results, and 25 188 stored records agree in every case where both are set).
        Only a blank is filled, and never over ``translated_text``: a translation is the one case
        where the analysed text genuinely has its own language. An unknown source language stays
        unknown — absence of evidence is not evidence of English.
        """
        if self.source.language and not self.content.language and not self.content.translated_text:
            self.content.language = self.source.language
        return self

    def canonical_dict(self) -> dict[str, Any]:
        """Reference JSON-compatible representation with UTC datetimes."""
        return self.model_dump(mode="json", exclude_none=False)

    def append_analysis_provenance(
        self,
        *,
        method: str,
        model: str | None = None,
        model_version: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Provenance:
        """Append an analysis-stage provenance event to the record's provenance list."""
        event = Provenance(
            method=method,
            model=model,
            model_version=model_version,
            created_at=datetime.now(UTC),
            metadata={"stage": "analysis", **(metadata or {})},
        )
        self.provenance.append(event)
        return event
