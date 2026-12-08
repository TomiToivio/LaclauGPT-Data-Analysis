"""Phase 2: discourse-theory analysis, structured output, storage and optional graph context.

Stage 2's scientific model lives in the TOMI-LOCKED ``discourse_theory/`` package; this one wraps
it with the envelope a pipeline needs: entity normalisation, a stored document, MongoDB
persistence and optional read-only graph context.
"""

from .schema import (
    PROMPT_VERSION,
    SCHEMA_VERSION,
    DiscourseAnalysis,
    InputRecord,
    validate_document,
)
from .structured_output import build_document, stored_view

__all__ = [
    "DiscourseAnalysis",
    "InputRecord",
    "PROMPT_VERSION",
    "SCHEMA_VERSION",
    "build_document",
    "stored_view",
    "validate_document",
]
