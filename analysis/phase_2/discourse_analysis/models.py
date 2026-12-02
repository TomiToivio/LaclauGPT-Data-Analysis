"""Phase 2 records: the handoff from phase 1 and the discourse result (#675).

Phase 2 is deliberately a reader of phase 1's persisted output. It does not
import the phase-1 package, does not read video files and does not require a
GPU. The only inputs are the source text and the social-semiotic analysis that
phase 1 already wrote.

The first implementation keeps the model output as human-readable analysis and
does not invent a second taxonomy of discourse fields. The boundary models are
small on purpose: the issue asks for minimal Pydantic contracts, not a parallel
schema framework.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class StepStatus(StrEnum):
    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"


class Phase1Handoff(BaseModel):
    """One source as phase 2 receives it from phase 1.

    ``social_semiotics`` is the human-readable phase-1 analysis. ``text`` is
    optional because a phase-1 record can be media-only; the analysis is the
    minimum evidence phase 2 needs.
    """

    source_id: str = Field(min_length=1)
    project_id: str = Field(min_length=1)
    social_semiotics: str = ""
    text: str = ""
    modes_available: list[str] = Field(default_factory=list)
    transcript: str = ""
    image_description: str = ""
    video_description: str = ""

    @field_validator("source_id", "project_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class DiscourseResult(BaseModel):
    """What the phase-2 model produced for one source."""

    analysis: str = Field(min_length=1)
    prompt_version: str = "draft-v1"
    model: str = ""
    evidence_modes: list[str] = Field(default_factory=list)


class StepResult(BaseModel):
    step: str = "discourse_analysis"
    status: StepStatus
    output: dict[str, object] = Field(default_factory=dict)
    error: str = ""
    reason: str = ""

    @property
    def done(self) -> bool:
        return self.status is StepStatus.DONE
