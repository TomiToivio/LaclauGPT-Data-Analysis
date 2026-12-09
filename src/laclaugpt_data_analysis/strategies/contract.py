"""Result envelope and evidence rules shared by every optional analytical strategy.

A strategy is an *addition* to a finished core analysis, never a prerequisite for one. Two things
therefore have to be true of every strategy result, whichever theory it belongs to:

* it says which record, which model, which prompt, which codebook and which schema produced it, so a
  reader can tell two runs apart without reading the code;
* every claim it makes is attached to a verbatim span of the text the model was actually given, so a
  reviewer can check the claim against the source instead of trusting the label.

The envelope below is that common part. A strategy extends it with its own typed output
(`StrategyOutput` subclasses) rather than inventing a competing record schema, and the runner writes
the envelope, never a bare payload.

Model-reported confidence stays a self-report: it is kept apart from evidence verification and from
human review (`review.status` is `PROVISIONAL` until a researcher decides otherwise).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

#: Bumped when the envelope changes shape; stored results keep the version they were written with.
STRATEGY_RESULT_SCHEMA = "strategy-result/1"

#: Which part of the prompt input a quotation came from. Kept as a closed list so a strategy cannot
#: cite a section that was never shown to the model.
EVIDENCE_STAGES = ("content.text", "content.title", "core.analysis.summary")


class StrategyModel(BaseModel):
    """Strict base: an unknown field is a schema error, not silent extra output."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EvidenceLink(StrategyModel):
    """One verbatim span the strategy cites, tied to the record it came from."""

    evidence_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    stage: Literal["content.text", "content.title", "core.analysis.summary"]
    quote: str = Field(min_length=1)
    #: Position of the quotation inside the named section, when the model reported one. Offsets are
    #: not trusted on their own: the quotation is what is verified.
    start: int | None = Field(default=None, ge=0)


class StrategyOutput(StrategyModel):
    """The floor every strategy output has to meet before it may add its own fields.

    ``evidence`` is not optional. A strategy that produced no quotable span produced no finding and
    must say so in ``limitations`` instead of returning confident prose.
    """

    evidence: list[EvidenceLink] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ModelReference(StrategyModel):
    """Which model answered, on which endpoint, and whether a fallback produced it."""

    requested_model: str = ""
    actual_model: str = ""
    actual_mode: str = ""
    endpoint: str = ""
    fallback_used: bool = False
    attempts: int = 1


class PromptReference(StrategyModel):
    """The system prompt that was in force, identified by content rather than by filename."""

    prompt_id: str
    sha256: str
    chars: int = 0


class CodebookReference(StrategyModel):
    """The codebook a run was bound to, by content hash."""

    path: str = ""
    sha256: str = ""
    entries: int = 0


class ReviewState(StrategyModel):
    """Human review state. A pipeline run only ever writes ``PROVISIONAL``."""

    status: Literal["PROVISIONAL", "ACCEPTED", "REJECTED", "REVISED"] = "PROVISIONAL"
    reviewer: str = ""
    note: str = ""


class GraphContext(StrategyModel):
    """What optional graph retrieval returned, recorded even when it returned nothing."""

    status: Literal["disabled", "ok", "unavailable"] = "disabled"
    mode: str = "none"
    hits: list[str] = Field(default_factory=list)
    detail: str = ""


class StrategyResultEnvelope(StrategyModel):
    """One stored strategy result: identity, provenance, the output, and its review state."""

    schema_version: str = STRATEGY_RESULT_SCHEMA
    project_id: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    strategy_version: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    source_url: str = Field(min_length=1)
    core_status: str = ""
    core_summary_present: bool = False
    input_digest: str = Field(min_length=1)
    input_truncated: bool = False
    model: ModelReference = Field(default_factory=ModelReference)
    prompt: PromptReference
    codebook: CodebookReference = Field(default_factory=CodebookReference)
    output_schema: str = ""
    graph_context: GraphContext = Field(default_factory=GraphContext)
    status: Literal["provisional", "failed"] = "provisional"
    error: str = ""
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    review: ReviewState = Field(default_factory=ReviewState)
    output: dict[str, Any] = Field(default_factory=dict)

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("created_at must carry a timezone")
        return value

    def idempotency_key(self) -> str:
        """The identity of *this result*, independent of when it was written.

        Re-running the same strategy over the same record with the same prompt, codebook and model
        is the same result and must not create a second row; a changed prompt, codebook or model is
        a different result and must.
        """
        material = {
            "project_id": self.project_id,
            "strategy": self.strategy,
            "strategy_version": self.strategy_version,
            "source_id": self.source_id,
            "input_digest": self.input_digest,
            "prompt_sha256": self.prompt.sha256,
            "codebook_sha256": self.codebook.sha256,
            "model": self.model.actual_model,
            "schema": self.output_schema,
        }
        encoded = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


class EvidenceError(ValueError):
    """A cited quotation is not in the text the model was given."""


def validate_evidence(
    links: list[EvidenceLink], *, source_id: str, stages: Mapping[str, str]
) -> None:
    """Check every citation against the input the model actually saw.

    The rule is deliberately mechanical: the quotation must occur, character for character, inside
    the named section of *this* record. A quotation that has been paraphrased, translated, taken
    from another record or invented is rejected rather than repaired, because a repaired citation is
    no longer evidence.
    """
    seen: set[str] = set()
    for position, link in enumerate(links):
        where = f"evidence[{position}]"
        if link.evidence_id in seen:
            raise EvidenceError(f"{where}: duplicate evidence_id {link.evidence_id!r}")
        seen.add(link.evidence_id)
        if link.source_id != source_id:
            raise EvidenceError(f"{where}: cites source {link.source_id!r}, not {source_id!r}")
        section = stages.get(link.stage)
        if section is None:
            raise EvidenceError(f"{where}: unknown stage {link.stage!r}")
        if link.quote not in section:
            raise EvidenceError(f"{where}: quotation does not occur in {link.stage}")
