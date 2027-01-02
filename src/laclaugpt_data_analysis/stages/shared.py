"""Prepare the context sent to each model and retain historical stage imports.

Follow run_context for the inputs, capabilities for enabled methods,
audit_trail for actual attempts and run_provenance for model settings.
"""

from __future__ import annotations

import logging
from typing import Any

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..context_envelope import PromptEnvelope, build_prompt_envelope
from .audit_trail import append_stage as append_stage
from .audit_trail import now_iso as now_iso
from .audit_trail import record_plugin_failure as record_plugin_failure
from .capabilities import _AI26_CAPABILITIES as _AI26_CAPABILITIES
from .capabilities import _PHASE2_CAPABILITIES as _PHASE2_CAPABILITIES
from .capabilities import analysis_flags as analysis_flags
from .capabilities import analysis_phase as analysis_phase
from .capabilities import effective_stage_set as effective_stage_set
from .capabilities import enabled as enabled
from .capabilities import phase_allows as phase_allows
from .capabilities import validate_project_analysis_config as validate_project_analysis_config
from .run_context import GraphSink as GraphSink
from .run_context import PipelineContext as PipelineContext
from .run_context import Preprocessor as Preprocessor
from .run_context import VectorSink as VectorSink
from .run_provenance import codebook_context_audit as codebook_context_audit
from .run_provenance import codebook_revision_source as codebook_revision_source
from .run_provenance import model_run_metadata as model_run_metadata
from .run_provenance import project_config_sha256 as project_config_sha256

logger = logging.getLogger(__name__)


def memory_text(entries: list[CodebookEntry]) -> str:
    """Render codebook entries as a compact memory block for the prompt."""
    lines = []
    for entry in entries:
        aliases = ", ".join(entry.aliases)
        lines.append(
            f"- {entry.kind}: {entry.label}" + (f" (aliases: {aliases})" if aliases else "")
        )
    return "\n".join(lines)


def envelope_for_stage(
    record: CanonicalRecord,
    context: PipelineContext,
    *,
    task: str,
    codebook_entries: list[CodebookEntry],
    prompt_version: str,
    budget: int | None = None,
) -> PromptEnvelope:
    """Assemble the layered prompt envelope for one stage call.

    Memory context and codebook entries share the memory layer; the task text is
    the current operation. See `prompts/README.md` for the three-layer model.

    ``budget=None`` inherits the model-visible character budget from the environment
    (see :mod:`prompt_budget`); the envelope is bounded so a large record cannot push
    the task and the system prompt out of the model's context window (issue #372).
    """
    memory = "\n".join(
        part for part in (context.memory_context, memory_text(codebook_entries)) if part
    )
    return build_prompt_envelope(
        record,
        task=task,
        project_context=context.project_context,
        source_context=context.source_context,
        situational_context=context.situational_context,
        memory_context=memory,
        rag_context=context.rag_context,
        context_provenance=context.provenance,
        prompt_version=prompt_version,
        budget=budget,
    )


def render_prompt(envelope: PromptEnvelope, *, stage: str = "") -> tuple[str, dict[str, Any]]:
    """Render a stage prompt and log the model-visible size before the call.

    An oversize prompt used to be invisible: the server truncated it and the damage only
    showed up as a worse answer. Logging the size first means the cause is in the run log
    next to the failure instead of being inferred from it (issue #372, upstream #262).
    """
    text, report = envelope.render_with_report()
    logger.info(
        "prompt_visible stage=%s prompt_version=%s chars=%d est_tokens=%d budget=%d "
        "truncated=%s omitted=%s",
        stage or "unknown",
        envelope.prompt_version,
        report["used"],
        report["est_tokens"],
        report["budget"],
        ",".join(report["truncated"]) or "-",
        ",".join(report["omitted"]) or "-",
    )
    if report["truncated"] or report["omitted"]:
        logger.warning("prompt_budget %s", report["report_line"].replace("\n", " | "))
    return text, report
