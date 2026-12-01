"""Small, isolated phase-one handoff; not a replacement for CanonicalRecord."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_url: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    projects: list[str] = Field(default_factory=list)
    text: str = ""
    transcript: str = ""
    image: str | None = None
    video: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SocialSemiotics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1)
    actors: list[str]
    events: list[str]
    signs: list[str]
    political_content: list[str]
    ideological_content: list[str]
    uncertainty: list[str]


class Step(BaseModel):
    status: Literal["complete", "skipped", "error"]
    output: dict[str, Any] = Field(default_factory=dict)
    error: str = ""


class Record(BaseModel):
    schema_version: Literal["phase1-1"] = "phase1-1"
    source: Source
    steps: dict[str, Step] = Field(default_factory=dict)
