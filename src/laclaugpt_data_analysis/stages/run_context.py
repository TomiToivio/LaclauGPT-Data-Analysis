"""Describe the inputs and output destinations shared by all stages."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from pydantic import BaseModel, Field

from ..canonical import CanonicalRecord


class PipelineContext(BaseModel):
    """Everything a stage needs beyond the record being analysed.

    Context layers are kept separate rather than pre-merged because their
    *trust roles* differ: project context is framing, memory context is
    continuity (never source evidence), RAG context is retrieved background.
    Merging them early would destroy the distinction the audit trail depends on.
    """

    project_context: str = ""
    source_context: str = ""
    situational_context: str = ""
    memory_context: str = ""
    rag_context: str = ""
    provenance: dict[str, list[str]] = Field(default_factory=dict)
    config_revision: str = ""
    codebook_revision: str = ""
    # Which codebook this run used, as structured provenance rather than a hash
    # alone: effective id/version/fingerprint plus the public/private layers it was
    # assembled from. A declared field because PipelineContext drops unknown kwargs,
    # which is how the codebook identity went unrecorded in the first place (#459).
    codebook_provenance: dict[str, Any] = Field(default_factory=dict)
    context_revision: str = ""
    project_config_revision: str = ""
    project_config: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Stage output ports (infrastructure boundaries, not research decisions)
# ---------------------------------------------------------------------------


class GraphSink(Protocol):
    """Destination for the per-record discourse graph (optional)."""

    def write_graph(self, source_url: str, graph: dict[str, Any]) -> None: ...


class VectorSink(Protocol):
    """Destination for the record's embedding (optional)."""

    def upsert(self, source_url: str, text: str, metadata: dict[str, Any]) -> None: ...


# A preprocessor enriches a record with derived inputs (ASR, OCR, frames,
# translations) before the model stages run. It is injected rather than
# hard-coded so the same pipeline runs on a laptop, CSC Roihu or a server.
Preprocessor = Callable[[CanonicalRecord], dict[str, Any] | None]
