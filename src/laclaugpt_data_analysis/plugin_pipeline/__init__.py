"""Generic preprocess -> analysis plugins -> postprocess runtime.

The core deliberately knows nothing about Laclau, populism, framing, sentiment, or any
other substantive method. First-party and external methods implement the same versioned
plugin contract. Redis/distributed workers may wrap this runtime, but deployment remains
separate from the Collection and Visualization modules.

Implementations live in the sibling modules (contracts, registry, pipeline,
legacy); this package re-exports the surface the old single module exposed so
existing imports keep working.
"""

from __future__ import annotations

from .contracts import (
    AnalysisPlugin,
    CorpusAnalysisPlugin,
    InterpretationMode,
    PipelineResult,
    PluginContext,
    PluginScope,
    PluginSelection,
    PluginSpec,
    _stable_hash,
)
from .legacy import (
    LegacyLaclauPlugin,
)
from .pipeline import (
    AnalysisPipeline,
    Postprocessor,
    Preprocessor,
)
from .registry import (
    PluginRegistry,
)

__all__ = [
    "AnalysisPipeline",
    "AnalysisPlugin",
    "CorpusAnalysisPlugin",
    "InterpretationMode",
    "LegacyLaclauPlugin",
    "PipelineResult",
    "PluginContext",
    "PluginRegistry",
    "PluginScope",
    "PluginSelection",
    "PluginSpec",
    "Postprocessor",
    "Preprocessor",
    "_stable_hash",
]
