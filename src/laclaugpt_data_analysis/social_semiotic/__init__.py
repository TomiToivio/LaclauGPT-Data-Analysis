"""Method contract for descriptive multimodal social-semiotic pre-analysis.

This stage stops before discourse, ideology, sentiment, partisan, or populism
classification. It turns heterogeneous source material into an evidence-preserving
description for later LLM Structuralism and Laclau analysis.

Method lineage: Halliday/SFL; Kress and van Leeuwen multimodal social semiotics;
Martinec and Salway intersemiosis; and Wanselin, Danielsson and Wikman (2022).
Video/audio/platform support is an explicit LaclauGPT extension of a framework
demonstrated on static educational texts and therefore requires validation.

Implementations live in the sibling modules (normalisation, models, boundary);
this package re-exports the surface the old single module exposed so existing
imports keep working.
"""

from __future__ import annotations

from .boundary import (
    PROHIBITED_PREANALYSIS_KEYS,
    assert_preanalysis_boundary,
)
from .models import (
    CircumstanceObservation,
    CompositionObservation,
    Confidence,
    ConnotationObservation,
    EventCandidate,
    EvidencePointer,
    IntermodalRelation,
    Mode,
    MultimodalFrameProposal,
    MultimodalSummaryProposal,
    ParticipantObservation,
    ProcessObservation,
    SemioticResource,
    SignObservation,
    SignRelation,
    UncertaintyObservation,
)
from .normalisation import (
    _CATCH_ALL_MEMBER,
    _LITERAL_SIMILARITY_FLOOR,
    _TAXONOMY_CATCH_ALL_FIELDS,
    _TAXONOMY_SUBSTITUTION_LIMIT,
    _TAXONOMY_SUBSTITUTIONS,
    StrictMethodModel,
    TaxonomyToleranceMixin,
    _has_negation_prefix_mismatch,
    _normalise_literal_field,
    _normalise_literal_member,
    _normalise_taxonomy_payload,
    _record_taxonomy_substitution,
    drain_taxonomy_substitutions,
    taxonomy_catch_all_fields,
)

__all__ = [
    "CircumstanceObservation",
    "CompositionObservation",
    "Confidence",
    "ConnotationObservation",
    "EventCandidate",
    "EvidencePointer",
    "IntermodalRelation",
    "Mode",
    "MultimodalFrameProposal",
    "MultimodalSummaryProposal",
    "PROHIBITED_PREANALYSIS_KEYS",
    "ParticipantObservation",
    "ProcessObservation",
    "SemioticResource",
    "SignObservation",
    "SignRelation",
    "StrictMethodModel",
    "TaxonomyToleranceMixin",
    "UncertaintyObservation",
    "_CATCH_ALL_MEMBER",
    "_LITERAL_SIMILARITY_FLOOR",
    "_TAXONOMY_CATCH_ALL_FIELDS",
    "_TAXONOMY_SUBSTITUTIONS",
    "_TAXONOMY_SUBSTITUTION_LIMIT",
    "_has_negation_prefix_mismatch",
    "_normalise_literal_field",
    "_normalise_literal_member",
    "_normalise_taxonomy_payload",
    "_record_taxonomy_substitution",
    "assert_preanalysis_boundary",
    "drain_taxonomy_substitutions",
    "taxonomy_catch_all_fields",
]
