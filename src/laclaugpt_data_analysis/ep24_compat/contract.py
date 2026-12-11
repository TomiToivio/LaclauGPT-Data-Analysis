"""EP24-compatible Stage 0-1 enrichment contract — **review-only, not activated** (#866).

Owner directive is TomiToivio/LaclauGPT#228. This module is additive: it defines what an EP24-compatible
enrichment record must look like so that it can be reviewed before anything writes one. Nothing here is imported
by the live pipeline, no prompt here is wired to a stage, and no collection is touched.

The rules encoded below are the ones that would be expensive to retrofit:

* **Abstention is a value, not an absence.** A record that could not decide says so, and why. Dropping the
  decision would make "no sentiment" and "no opinion expressed" the same fact.
* **A mention points at the text it came from.** Every surface carries an original offset and the quote that
  justifies it, so a reviewer can check the claim without trusting the model.
* **Candidates are never silently blended.** A fuzzy match is a list with scores and a resolution status;
  collapsing it to one id throws away the disagreement that *is* the finding (#833).
* **Privacy is a default, not a setting.** An unidentified person is anonymous — no canonical id, no display
  name — unless identity rests on an approved roster or a corroborated public role. Anonymous is not a claim
  about the arena; it is the absence of a claim about identity.
* **A date is never invented.** An event with no explicit or publisher-derived date carries no date.
* **An unavailable model is recorded, not hidden.** EP24 spans many languages with no local model; that is a
  provenance fact about the record, not a reason to drop it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "ep24-compatible-stage0-1/1"

#: AI26 is an English/Finnish study; EP24 is multilingual and must not be filtered by language.
LANGUAGE_POLICY: dict[str, frozenset[str] | None] = {"ai26": frozenset({"en", "fi"}), "ep24": None}

Resolution = Literal["resolved", "ambiguous", "abstained"]
Polarity = Literal[-1, 0, 1]
Voice = Literal["author", "quoted", "reported", "unknown"]


class Span(BaseModel):
    """A half-open character range in the *original* text."""

    model_config = ConfigDict(extra="forbid")

    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> "Span":
        if self.end <= self.start:
            raise ValueError("span end must be greater than start")
        return self


class TypedCandidate(BaseModel):
    """One possible identity for a mention. Never auto-selected."""

    model_config = ConfigDict(extra="forbid")

    canonical_id: str
    score: float = Field(ge=0.0, le=1.0)
    method: Literal["spacy_alias", "entity_ruler", "fuzzy", "registry_exact"]


class Mention(BaseModel):
    """A typed entity mention with its evidence and its resolution state."""

    model_config = ConfigDict(extra="forbid")

    surface: str
    span: Span
    native_label: str = ""
    type_id: str
    type_source: Literal["spacy_label", "entity_ruler", "alias_registry", "llm_candidate"]
    candidates: list[TypedCandidate] = Field(default_factory=list)
    resolution: Resolution = "abstained"
    canonical_id: str | None = None
    evidence_quote: str = ""
    # Person mentions only. Absent for organisations, places and events.
    identity_basis: Literal["approved_roster", "corroborated_public_role"] | None = None
    #: Which authorised roster backs the identity. Required when the basis is a roster, so an identity
    #: never rests on an unnamed registry (owner decision 2026-12-10: the legacy workbook is approved).
    roster_id: str | None = None
    privacy_class: Literal["public_figure", "anonymous"] | None = None
    display_name: str | None = None

    @model_validator(mode="after")
    def _resolution_is_coherent(self) -> "Mention":
        if self.resolution == "resolved" and not self.canonical_id:
            raise ValueError("a resolved mention must name a canonical id")
        if self.resolution == "ambiguous" and len(self.candidates) < 2:
            raise ValueError("an ambiguous mention must carry at least two candidates")
        if self.resolution == "abstained" and self.canonical_id:
            raise ValueError("an abstained mention must not assert an identity")
        return self

    @model_validator(mode="after")
    def _privacy_is_a_default(self) -> "Mention":
        """Anonymous is the default, and it forbids naming the person."""
        if self.privacy_class == "anonymous":
            if self.canonical_id or self.display_name:
                raise ValueError(
                    "an anonymous person must not carry a canonical id or a display name"
                )
            if self.identity_basis is not None:
                raise ValueError("an anonymous person has no identity basis")
        if self.privacy_class == "public_figure" and self.identity_basis is None:
            raise ValueError(
                "a public figure needs an approved roster or a corroborated public role"
            )
        if self.identity_basis == "approved_roster":
            from .decisions import APPROVED_ROSTERS

            if not self.roster_id:
                raise ValueError("an approved-roster identity must name its roster")
            if self.roster_id not in APPROVED_ROSTERS:
                raise ValueError(
                    f"roster {self.roster_id!r} is not approved; approved: {sorted(APPROVED_ROSTERS)}"
                )
        elif self.roster_id:
            raise ValueError("only an approved-roster identity carries a roster id")
        return self


class TopicSignal(BaseModel):
    """A topic is an approved signifier candidate; it is not a theoretically privileged category."""

    model_config = ConfigDict(extra="forbid")

    signifier_id: str
    span: Span | None = None
    evidence_quote: str = ""
    status: Literal["matched", "not_matched", "abstained"] = "abstained"
    #: ManifestoBERTa and similar are comparison instruments, never the theoretical role of the topic.
    comparison_only: bool = False
    #: The paper-theme this signifier belongs to, when it belongs to one (owner decision 2026-12-10:
    #: the paper's themes are the theme vocabulary for now).
    theme_id: str | None = None

    @model_validator(mode="after")
    def _theme_is_the_paper_vocabulary(self) -> "TopicSignal":
        if self.theme_id is not None and not self.theme_id.startswith("paper.theme."):
            raise ValueError(
                f"theme {self.theme_id!r} is not from the paper's theme vocabulary (paper.theme.<label>)"
            )
        return self

    @model_validator(mode="after")
    def _matched_needs_evidence(self) -> "TopicSignal":
        if self.status == "matched" and not self.evidence_quote.strip():
            raise ValueError("a matched signifier must quote the text that matched")
        return self


class TargetedSentiment(BaseModel):
    """Sentiment about a *named target*, never a document-level mood score (#228)."""

    model_config = ConfigDict(extra="forbid")

    target_span: Span | None = None
    target_id: str | None = None
    target_type: str = ""
    polarity: Polarity = 0
    voice: Voice = "unknown"
    model: str = ""
    language: str = ""
    abstained: bool = False
    abstention_reason: str = ""
    evidence_quote: str = ""

    @model_validator(mode="after")
    def _abstention_is_explicit(self) -> "TargetedSentiment":
        if self.abstained:
            if not self.abstention_reason:
                raise ValueError("an abstained sentiment must say why")
            if self.polarity != 0:
                raise ValueError("an abstained sentiment must not carry a polarity")
        if not self.abstained and self.polarity != 0 and not self.evidence_quote.strip():
            raise ValueError("a non-neutral polarity must quote its evidence")
        return self


class EventReference(BaseModel):
    """An event link. A date exists only when the text or the publisher supplied one."""

    model_config = ConfigDict(extra="forbid")

    label: str
    date: str | None = None
    date_basis: Literal["explicit_text", "publisher_metadata", "unknown"] = "unknown"
    place: str | None = None
    #: Geocoding belongs to the spatial/temporal strategies (#843/#846), not to Stage 0.
    geocode: dict[str, float] | None = None

    @model_validator(mode="after")
    def _no_invented_dates(self) -> "EventReference":
        if self.date and self.date_basis == "unknown":
            raise ValueError("a date with unknown basis is an invented date")
        return self


class Stage0Envelope(BaseModel):
    """Stage 0 output for one record: immutable once written."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    project_id: str
    source_id: str
    input_sha256: str
    language: str
    language_confidence: float = Field(ge=0.0, le=1.0)
    #: True when no local model supported this language. The record survives; the field tells the reader why
    #: the enrichment is thin.
    model_unavailable: bool = False
    model: str = ""
    prompt_ref: str = ""
    mentions: list[Mention] = Field(default_factory=list)
    topics: list[TopicSignal] = Field(default_factory=list)
    sentiment: list[TargetedSentiment] = Field(default_factory=list)
    events: list[EventReference] = Field(default_factory=list)
    abstentions: list[str] = Field(default_factory=list)
    created_at: str = ""

    @model_validator(mode="after")
    def _language_policy(self) -> "Stage0Envelope":
        allowed = LANGUAGE_POLICY.get(self.project_id)
        if allowed is not None and self.language not in allowed:
            raise ValueError(f"{self.project_id} allows {sorted(allowed)}; got {self.language!r}")
        return self

    @model_validator(mode="after")
    def _unavailable_model_is_explained(self) -> "Stage0Envelope":
        if self.model_unavailable and not self.model:
            raise ValueError(
                "a record with no model must still name the model that was unavailable"
            )
        return self


class ModalityEvidence(BaseModel):
    """Evidence from one modality, for Stage 1 reconciliation."""

    model_config = ConfigDict(extra="forbid")

    modality: Literal["text", "transcript", "image_alt", "video_description", "metadata"]
    span: Span | None = None
    quote: str = ""
    confidence: float = Field(ge=0.0, le=1.0)


class ReconciledMention(BaseModel):
    """A Stage 0 mention after Stage 1 looked at the whole record. The Stage 0 mention is never edited."""

    model_config = ConfigDict(extra="forbid")

    stage0_index: int = Field(ge=0)
    resolution: Resolution
    canonical_id: str | None = None
    agreement: Literal["unchanged", "corroborated", "contradicted", "extended"] = "unchanged"
    modality_evidence: list[ModalityEvidence] = Field(default_factory=list)
    notes: str = ""


class Stage1Reconciled(BaseModel):
    """Stage 1 output: reconciliation, not overwriting."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = SCHEMA_VERSION
    source_id: str
    stage0_input_sha256: str
    mentions: list[ReconciledMention] = Field(default_factory=list)
    unresolved: list[str] = Field(default_factory=list)
