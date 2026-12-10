"""EP24-compatible Stage 0-1 contract (#866). Review-only: not imported by the live pipeline."""

from __future__ import annotations

from .contract import (
    SCHEMA_VERSION,
    EventReference,
    Mention,
    ModalityEvidence,
    ReconciledMention,
    Span,
    Stage0Envelope,
    Stage1Reconciled,
    TargetedSentiment,
    TopicSignal,
    TypedCandidate,
)

__all__ = [
    "SCHEMA_VERSION",
    "EventReference",
    "Mention",
    "ModalityEvidence",
    "ReconciledMention",
    "Span",
    "Stage0Envelope",
    "Stage1Reconciled",
    "TargetedSentiment",
    "TopicSignal",
    "TypedCandidate",
]
