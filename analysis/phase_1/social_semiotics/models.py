"""The records phase 1 reads and writes (#675).

Phase 1 turns one source item into a description: text, a keyframe, a video, transcripts, and a
human-readable social-semiotic analysis of what the item represents and says.

The models are deliberately small. The issue asks for "straightforward, documented database records and
simple Pydantic models at the phase boundaries", so this file contains what crosses a boundary and
nothing else: no codebooks, no context injection, no entity canonicalisation, no RAG.

Two rules hold the design together:

* **A step is either done or it is not.** `StepStatus` has no "partially" — a step that raised is
  `failed` with its error, and a step that had nothing to do is `skipped` with a reason. Resuming means
  "run the steps that are not `done`", which only works if "done" is unambiguous.
* **Skipping is a result, not an absence.** A text-only item has no image and no video; those steps are
  recorded as `skipped` with a reason, so a reader can tell "nothing to look at" from "we forgot to look".
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

#: The five phase-1 steps, in the order the pipeline runs them. The names match the file names.
STEPS = (
    "preprocess",
    "multimodal_analysis",
    "video_analysis",
    "social_semiotics",
    "postprocess",
)


#: The modes one item can have. Recorded per run, because an analysis of a silent video and an analysis
#: of a video with sound are different claims, and a reader must be able to tell them apart without
#: reading the logs.
ALL_MODES = ("text", "transcript", "image", "video")


class StepStatus(StrEnum):
    """How a step ended. `done` is the only status a resume may skip."""

    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"


class SourceItem(BaseModel):
    """One thing to analyse: a post, an article, a video, a photograph.

    `text` is the source's own words and must survive unchanged — every later step may only add to it.
    `image_path` and `video_path` are local paths to materialised media; a text-only item leaves both
    empty and its media steps skip themselves.
    """

    source_id: str = Field(min_length=1, description="stable canonical id, e.g. the source_url")
    project_id: str = Field(min_length=1, description="AI26, FI27, EP24 … never inferred")
    text: str = ""
    title: str = ""
    language: str = "fi"
    image_path: str = ""
    video_path: str = ""

    @field_validator("source_id", "project_id")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()

    @property
    def has_image(self) -> bool:
        return bool(self.image_path)

    @property
    def has_video(self) -> bool:
        return bool(self.video_path)


class StepResult(BaseModel):
    """What one step produced for one source, and how it ended.

    `output` is a plain dict because the steps genuinely produce different things (a transcript, a
    description, a rendered analysis). Typing each one separately would add five models whose only reader
    is the next step.
    """

    step: str
    status: StepStatus
    output: dict[str, Any] = Field(default_factory=dict)
    error: str = ""
    reason: str = ""

    @field_validator("step")
    @classmethod
    def _known_step(cls, value: str) -> str:
        if value not in STEPS:
            raise ValueError(f"unknown step {value!r}; expected one of {', '.join(STEPS)}")
        return value

    @property
    def done(self) -> bool:
        return self.status is StepStatus.DONE


class Phase1Result(BaseModel):
    """Everything phase 1 produced for one source: the steps, in order, with their outcomes."""

    source_id: str
    project_id: str
    steps: list[StepResult] = Field(default_factory=list)

    def step(self, name: str) -> StepResult | None:
        return next((result for result in self.steps if result.step == name), None)

    @property
    def failed(self) -> list[StepResult]:
        return [result for result in self.steps if result.status is StepStatus.FAILED]

    @property
    def analysis(self) -> str:
        """The human-readable analysis, or an empty string when the step did not produce one."""
        result = self.step("social_semiotics")
        return str(result.output.get("analysis", "")) if result and result.done else ""

    @property
    def modes(self) -> dict[str, bool]:
        """Which modes this run actually had, derived from the steps rather than declared.

        A mode is available when a step produced it: text from preprocess, a transcript from the same
        step, an image from the image step, a video from the video step. Nothing here reads the source
        item, so the record cannot claim a mode the pipeline never touched.
        """
        prepared = self.step("preprocess")
        outputs = dict(prepared.output) if prepared is not None and prepared.done else {}
        multimodal = self.step("multimodal_analysis")
        video = self.step("video_analysis")
        return {
            "text": bool(outputs.get("text")),
            "transcript": bool(outputs.get("has_transcript")),
            "image": multimodal is not None and multimodal.done,
            "video": video is not None and video.done,
        }

    def record(self, result: StepResult) -> None:
        """Store a step result, replacing an earlier result for the same step.

        Replacing rather than appending is what makes a retry after a failure idempotent: the record holds
        the latest outcome, not a history of attempts. Attempts belong in the log, not in the data.
        """
        self.steps = [existing for existing in self.steps if existing.step != result.step] + [
            result
        ]
        self.steps.sort(key=lambda item: STEPS.index(item.step))
