"""Stage 0: lightweight, CPU-first text preprocessing and the relevance gate (issue #273).

Stage 0 runs *before* Stage 1 (multimodality) and does three things, none of them discourse
analysis:

1. **Enrichment** — language identification, entity mentions matched against a researcher-approved
   registry, topic labels from a versioned taxonomy, and cheap structural features.
2. **A policy decision** — approve, hold, or leave for manual review, against a project-scoped
   relevance policy. In gating modes anything uncertain is *held*, never rejected; nothing is
   ever deleted.
3. **A namespaced record** — one ``stage_0`` block carrying the evidence, the policy version and
   the decision provenance, so a later policy change can re-evaluate it without re-fetching.

The deterministic baseline here needs no model, no network and no service. Optional backends
(fastText/Lingua for language, RapidFuzz for fuzzy matching, spaCy for NER) are used only when they
are installed, and every one of them degrades to the deterministic path instead of failing.
"""

from .contract import Decision, Stage0Config, Stage0Result
from .entities import EntityRegistry, match_entities
from .langid import LanguageGuess, detect_language
from .policy import decide
from .runner import run_stage0
from .textnorm import normalize, structural_features
from .topics import TopicTaxonomy, classify_topics
from .translate import (
    GlossaryTranslator,
    TranslationConfig,
    TranslationOutcome,
    build_translator,
)

__all__ = [
    "Decision",
    "EntityRegistry",
    "GlossaryTranslator",
    "LanguageGuess",
    "Stage0Config",
    "Stage0Result",
    "TopicTaxonomy",
    "TranslationConfig",
    "TranslationOutcome",
    "build_translator",
    "classify_topics",
    "decide",
    "detect_language",
    "match_entities",
    "normalize",
    "run_stage0",
    "structural_features",
]

from .adapters import NullClassifier, TopicClassifier, enrich_with_spacy, spacy_available
from .config_io import dump_config, load_config
from .preflight import DispatchVerdict, check_dispatch

__all__ += [
    "DispatchVerdict",
    "NullClassifier",
    "TopicClassifier",
    "check_dispatch",
    "dump_config",
    "enrich_with_spacy",
    "load_config",
    "spacy_available",
]
