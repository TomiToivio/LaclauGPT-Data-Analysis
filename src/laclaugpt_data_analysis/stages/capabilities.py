"""Resolve configured analysis methods. A configured stage may still abstain."""

from __future__ import annotations

from typing import Any

from ..stage_contract import OPTIONAL_METHODS, stage_enabled
from .run_context import PipelineContext

# Maps a project capability flag (as written in a project's analysis config) to
# the pipeline surface it switches on. Optional methods are listed explicitly so
# an unknown flag is reported rather than silently ignored.
_AI26_CAPABILITIES = {
    "laclau": "discourse",
    "palonen": "discourse",
    "sociotechnical_imaginaries": "discourse",
    "sentiment": "summary_projection",
    "topics": "summary_projection",
    "entities": "summary_projection",
    "context_memory": "context",
    "temporal": "summary",
    "multimodal": "frame_summary",
    "sna": "phase2_optional",
    "ant": "phase2_optional",
    "valueflows": "phase2_optional",
}

# Historical configuration contract: these optional methods require
# analysis_phase >= 2. Keep the existing gate for compatibility; it is not
# a publication phase or a roadmap for the current pipeline.
_PHASE2_CAPABILITIES = frozenset(
    {"sna", "ant", "valueflows", "dna_statement_coding", "critical_ai"}
)


def analysis_flags(context: PipelineContext) -> dict[str, Any]:
    """Return the project's declared analysis capabilities, if any."""
    analysis = context.project_config.get("analysis") if context.project_config else None
    return dict(analysis) if isinstance(analysis, dict) else {}


def analysis_phase(context: PipelineContext) -> int:
    """Read the historical analysis_phase configuration value (default 1)."""
    value = context.project_config.get("analysis_phase", 1) if context.project_config else 1
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("analysis_phase must be an integer") from exc


def phase_allows(context: PipelineContext, key: str) -> bool:
    """Check whether the legacy configuration gate permits this capability."""
    return key not in _PHASE2_CAPABILITIES or analysis_phase(context) >= 2


def enabled(context: PipelineContext, key: str, *, default: bool = True) -> bool:
    """Resolve whether a capability is switched on for this run.

    Read an explicit flag first, then the legacy multimodal flag, then the
    caller's default. The historical configuration gate still applies. Callers
    pass `default=False` for capabilities that require explicit opt-in.
    """
    if key in OPTIONAL_METHODS:
        return stage_enabled(context.project_config, key) and phase_allows(context, key)
    flags = analysis_flags(context)
    if key in flags:
        value = flags[key]
    elif key == "multimodal" and context.project_config and key in context.project_config:
        # Compatibility with the pre-analysis config shape used before
        # project_config.analysis became the canonical capability namespace.
        # It is still an explicit opt-in, never an inferred activation.
        value = context.project_config[key]
    else:
        value = default
    if isinstance(value, dict):
        configured = bool(value.get("enabled", default))
    else:
        configured = bool(value)
    return configured and phase_allows(context, key)


def effective_stage_set(context: PipelineContext) -> list[str]:
    """List explicitly enabled analysis capabilities, in stable sorted order.

    Recorded on every result so readers can see which capabilities were configured.
    This is not a completion log; stage outputs record what actually happened.
    """
    stages: list[str] = []
    for key, implementation in _AI26_CAPABILITIES.items():
        if enabled(context, key, default=False) and implementation:
            stages.append(key)
    for key in ("dna_statement_coding", "critical_ai"):
        if enabled(context, key, default=False):
            stages.append(key)
    return sorted(stages)


def validate_project_analysis_config(context: PipelineContext) -> None:
    """Reject an analysis config that names a capability the pipeline lacks.

    A typo in a project's analysis config would otherwise silently disable a
    stage, so this fails loudly instead.
    """
    flags = analysis_flags(context)
    if not flags:
        return
    unknown = sorted(set(flags) - set(_AI26_CAPABILITIES) - {"dna_statement_coding", "critical_ai"})
    if unknown:
        raise ValueError(f"unknown analysis capability flag(s): {', '.join(unknown)}")
    phase = analysis_phase(context)
    if phase < 1:
        raise ValueError("analysis_phase must be >= 1")
