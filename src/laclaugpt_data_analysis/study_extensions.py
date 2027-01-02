"""Opt-in study addenda. No scheduler, storage mutation or core prompt modification."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .project_registry import load_project

Verdict = Literal["yes", "no", "uncertain", "not_yet_assessed"]


class Contract(BaseModel):
    """Study contract specification with model, version and schema fields."""
    model_config = ConfigDict(extra="forbid", frozen=True)


def fingerprint(value: BaseModel) -> str:
    """SHA-256 hash of a frozen Contract's canonical JSON for deduplication."""
    payload = json.dumps(value.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


class CoreRun(Contract):
    """Immutable provenance of one core prompt execution — hashed for dedup and reuse."""

    source_url: str = Field(min_length=1)
    source_revision: str = Field(min_length=1)
    schema_version: str = Field(min_length=1)
    codebook_version: str = Field(min_length=1)
    prompt_hash: str = Field(min_length=1)
    context_hash: str = Field(min_length=1)
    model_fingerprint: str = Field(min_length=1)
    run_id: str = Field(min_length=1)

    def reusable_for(self, other: CoreRun) -> bool:
        """Whether two runs are identical in every way except the generated run_id."""
        return self.model_dump(exclude={"run_id"}) == other.model_dump(exclude={"run_id"})


class ContextEntry(Contract):
    """One verified (or not) piece of context attached to an actor, topic or event."""

    subject_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    source_locator: str = Field(min_length=1)
    observed_at: AwareDatetime
    valid_from: AwareDatetime
    valid_to: AwareDatetime | None = None
    verification: Literal["verified", "unverified", "contradicted"]
    text: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def valid_interval(self) -> ContextEntry:
        if self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("invalid context validity interval")
        return self


class ContextSnapshot(Contract):
    """Time-stamped collection of context entries available for a study question."""

    as_of: AwareDatetime
    entries: tuple[ContextEntry, ...] = Field(max_length=20)

    @model_validator(mode="after")
    def no_future_context(self) -> ContextSnapshot:
        for entry in self.entries:
            if (
                entry.observed_at > self.as_of
                or entry.valid_from > self.as_of
                or (entry.valid_to and entry.valid_to <= self.as_of)
            ):
                raise ValueError("context not available at source date")
        return self


def snapshot(entries: tuple[ContextEntry, ...], as_of: datetime) -> ContextSnapshot:
    """Filter entries available at ``as_of`` and return a validated snapshot."""
    if as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone aware")
    eligible = tuple(
        entry
        for entry in entries
        if entry.observed_at <= as_of
        and entry.valid_from <= as_of
        and (entry.valid_to is None or as_of < entry.valid_to)
    )
    return ContextSnapshot(as_of=as_of, entries=eligible)


class Provenance(Contract):
    """Source of the prompt and model used for one generation."""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    prompt_id: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    prompt_hash: str = Field(min_length=1)
    rendered_prompt_hash: str = Field(min_length=1)


class RelevanceProposal(Contract):
    """One agent's verdict on whether a source URL is relevant to a study question."""

    source_url: str = Field(min_length=1)
    source_revision: str = Field(min_length=1)
    study_id: str
    policy_version: str = Field(min_length=1)
    verdict: Verdict
    final: bool = False
    evidence_ids: tuple[str, ...] = ()
    rationale: str = Field(min_length=1)
    context_snapshot_id: str = Field(min_length=1)
    provenance: Provenance | None = None

    @model_validator(mode="after")
    def check_verdict(self) -> RelevanceProposal:
        load_project(self.study_id)
        if self.verdict in ("yes", "no") and (not self.evidence_ids or not self.provenance):
            raise ValueError("decisive verdict requires source evidence and provenance")
        if self.final and self.verdict == "not_yet_assessed":
            raise ValueError("unassessed material cannot be final")
        return self


class QuestionDefinition(Contract):
    """A study question with fixed wording, stage assignment and answer type."""

    study_id: str
    question_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    wording: str = Field(min_length=1)
    stage_id: str = Field(min_length=1)
    answer_type: Literal["text", "boolean"]
    allow_abstention: bool = True


class QuestionAnswer(Contract):
    """One agent's response to a study question with answer, evidence and provenance."""

    core: CoreRun
    question: QuestionDefinition
    context_snapshot_id: str = Field(min_length=1)
    answer: str | bool | None = None
    evidence_ids: tuple[str, ...] = ()
    uncertainty: str = ""
    provenance: Provenance

    @model_validator(mode="after")
    def check_answer(self) -> QuestionAnswer:
        load_project(self.question.study_id)
        if self.answer is None:
            if not self.question.allow_abstention or not self.uncertainty:
                raise ValueError("abstention must be allowed and explained")
        else:
            expected = str if self.question.answer_type == "text" else bool
            if type(self.answer) is not expected or not self.evidence_ids:
                raise ValueError("typed answer requires source evidence")
        return self


def check_evidence(ids: tuple[str, ...], source_evidence: dict[str, str]) -> None:
    """Verify every evidence id exists and is non-empty in the source dictionary."""
    if any(not source_evidence.get(item, "").strip() for item in ids):
        raise ValueError("unknown or empty source evidence; context is not evidence")
