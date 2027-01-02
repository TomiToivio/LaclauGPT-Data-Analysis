"""Optional evidence-linked Discourse Network Analyzer statement coding.

The stage proposes DNA-compatible actor-concept statements from a CanonicalRecord while
reusing the repository's canonical DiscourseStatement. It is disabled by default and
keeps LLM output provisional for human review. Implementations live in the sibling
modules (models, config, coding, stage); this package re-exports the surface the old
single module exposed so existing imports keep working.
"""

from __future__ import annotations

from .coding import (
    _agreement,
    _append_stage,
    _build_envelope,
    _candidate_to_statement,
    _filtered_previous_analysis,
    _memory_text,
    _record_id,
    _slug,
    _stable_id,
    _validated_span,
)
from .config import (
    dna_statement_coding_config,
    dna_statement_coding_enabled,
)
from .models import (
    AgreementStatus,
    ConceptMode,
    DNAConceptCandidate,
    DNAEntityCandidate,
    DNAStatementBatch,
    DNAStatementCandidate,
    DNAStatementCodingConfig,
    DuplicatePolicy,
)
from .stage import (
    run_optional_dna_statement_coding,
)

__all__ = [
    "AgreementStatus",
    "ConceptMode",
    "DNAConceptCandidate",
    "DNAEntityCandidate",
    "DNAStatementBatch",
    "DNAStatementCandidate",
    "DNAStatementCodingConfig",
    "DuplicatePolicy",
    "_agreement",
    "_append_stage",
    "_build_envelope",
    "_candidate_to_statement",
    "_filtered_previous_analysis",
    "_memory_text",
    "_record_id",
    "_slug",
    "_stable_id",
    "_validated_span",
    "dna_statement_coding_config",
    "dna_statement_coding_enabled",
    "run_optional_dna_statement_coding",
]
