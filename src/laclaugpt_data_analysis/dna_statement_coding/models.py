"""Pydantic models and type aliases for evidence-linked DNA statement coding."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from ..social_semiotic import TaxonomyToleranceMixin

AgreementStatus = Literal["coded", "ambiguous", "not_applicable", "abstain"]
ConceptMode = Literal["codebook_or_provisional", "codebook_only", "open"]
DuplicatePolicy = Literal["preserve", "collapse_document_actor_concept_agreement"]


class DNAEntityCandidate(BaseModel):
    """An actor as the coder proposes it: a canonical id when one matched, otherwise only the surface label."""

    id: str | None = None
    label: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalise_label_alias(cls, value: Any) -> Any:
        """Map the unambiguous ``name`` alias onto the canonical ``label`` (#986).

        The schema says ``label``; models occasionally emit a speaker object with
        ``name`` instead. Accept the alias only where the mapping is deterministic:
        fill a missing/blank label from ``name``, collapse a matching pair, and reject
        a disagreeing pair rather than guessing. A missing or blank speaker is never
        fabricated - the statement-level speaker check still applies.
        """
        if not isinstance(value, Mapping) or "name" not in value:
            return value
        normalised = dict(value)
        name = normalised.pop("name")
        if name is None or (isinstance(name, str) and not name.strip()):
            return normalised
        if not isinstance(name, str):
            raise ValueError("speaker name must be text")
        label = normalised.get("label")
        if label is not None:
            if not isinstance(label, str):
                raise ValueError("speaker label must be text")
            if label.strip():
                if label.strip() != name.strip():
                    raise ValueError(
                        "DNA speaker label and name alias disagree; refusing to guess a speaker"
                    )
                return normalised
        normalised["label"] = name.strip()
        return normalised


class DNAConceptCandidate(BaseModel):
    """A concept as the coder proposes it, including the original surface text and whether the mapping to the canonical vocabulary is provisional."""

    id: str | None = None
    label: str
    original_text: str | None = None
    provisional: bool = False
    mapping_confidence: float | None = Field(default=None, ge=0, le=1)


class DNAStatementCandidate(TaxonomyToleranceMixin):
    """One actor-concept-agreement statement: the unit Discourse Network Analysis counts, with the evidence span that supports it."""

    person: DNAEntityCandidate | None = None
    organization: DNAEntityCandidate | None = None
    concept: DNAConceptCandidate
    agreement: bool | None = None
    agreement_status: AgreementStatus = "abstain"
    evidence_text: str
    start: int | None = Field(default=None, ge=0)
    stop: int | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty_reason: str | None = None
    notes: str | None = None
    attribution: Literal["own", "reported", "quoted", "unknown"] = "unknown"

    @model_validator(mode="after")
    def validate_actor_and_agreement(self) -> "DNAStatementCandidate":
        person = self.person.label.strip() if self.person and self.person.label else ""
        organisation = (
            self.organization.label.strip() if self.organization and self.organization.label else ""
        )
        if self.agreement_status == "coded" and self.agreement is None:
            raise ValueError("coded agreement requires true or false")
        if self.agreement_status != "coded" and self.agreement is not None:
            raise ValueError("non-coded agreement must be null")
        if not person and not organisation:
            raise PydanticCustomError(
                "dna_missing_speaker", "DNA statement requires a person or organization speaker"
            )
        return self


class DNAStatementBatch(BaseModel):
    """The coding output of one document: statements plus the reasons the coder abstained, tagged with the batch schema version."""

    schema_version: str = "dna-statement-coding-v1"
    statements: list[DNAStatementCandidate] = Field(default_factory=list)
    abstentions: list[str] = Field(default_factory=list)
    _original_indices: list[int] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def separate_missing_speakers(cls, value: Any, handler: Any) -> "DNAStatementBatch":
        """Only speaker absence can become an abstention. Preserve all other errors."""
        try:
            return handler(value)
        except ValidationError as exc:
            if not isinstance(value, dict) or not isinstance(value.get("statements"), list):
                raise
            missing = set()
            for error in exc.errors(include_input=False):
                loc = error["loc"]
                if (
                    error["type"] != "dna_missing_speaker"
                    or len(loc) != 2
                    or loc[0] != "statements"
                ):
                    raise
                missing.add(loc[1])
            kept = [i for i in range(len(value["statements"])) if i not in missing]
            reasons = [f"statement {i + 1}: missing speaker" for i in sorted(missing)]
            batch = handler(
                {
                    **value,
                    "statements": [value["statements"][i] for i in kept],
                    "abstentions": [*value.get("abstentions", []), *reasons],
                }
            )
            # Statement IDs depend on the original one-based row position.
            batch._original_indices = [i + 1 for i in kept]
            return batch

    def indexed_statements(self):
        if self._original_indices:
            return zip(self._original_indices, self.statements, strict=True)
        return enumerate(self.statements, start=1)


class DNAStatementCodingConfig(BaseModel):
    """Project-level DNA statement coding configuration; disabled by default."""

    enabled: bool = False
    provider: str | None = None
    model: str | None = None
    prompt_version: str = "v1"
    concept_mode: ConceptMode = "codebook_or_provisional"
    require_binary_agreement: bool = False
    duplicate_policy: DuplicatePolicy = "preserve"
    include_prior_analysis: bool = True
    include_rag: bool = True
    include_periodic_context: bool = False
