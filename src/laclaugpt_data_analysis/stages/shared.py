"""Shared infrastructure for the active analysis stages.

Everything in this module is *plumbing*, not research logic. A researcher reading
`preprocess.py`, `frame.py`, `summary.py`, `laclau.py` or `postprocess.py` should
not have to wade through it; an engineer follows imports here when they need to
know how a stage is wired.

What lives here:

* `PipelineContext` — the per-run inputs a stage needs beyond the record itself
  (project/memory/RAG context, codebook and config revisions, the project's
  capability configuration).
* `append_stage` — how a stage records what it did into the record's audit trail.
* `envelope_for_stage` — builds the prompt envelope (the layered system/context/task
  stack documented in `prompts/README.md`) that every model-calling stage sends.
* `model_run_metadata` — the provenance block attached to every model call, so a
  result can be traced back to the exact prompt, config revision and model.
* Capability resolution (`enabled`, `effective_stage_set`, legacy configuration gating) — which
  optional analysis capabilities a project has switched on.

Nothing here calls a model or decides anything about the research method.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry, entries_fingerprint
from ..context_envelope import PromptEnvelope, build_prompt_envelope
from ..llm.base import effective_generation_settings, generation_fingerprint
from ..llm.structured_output import effective_structured_options
from ..stage_contract import OPTIONAL_METHODS, stage_enabled

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Run context
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Capability configuration
# ---------------------------------------------------------------------------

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


def record_plugin_failure(record: CanonicalRecord, name: str, exc: BaseException) -> None:
    """Record an optional method's failure without blocking the canonical core (#949, #380).

    Only the exception class is stored. The message is deliberately not kept or logged: exception
    strings routinely carry the source span being analysed, and a private corpus does not become
    publishable because the text arrived inside a traceback (#515). The class name is enough to
    tell an operator what broke without duplicating corpus content into a second store.

    A failure is recorded, never silently swallowed: `analysis.plugin_failures` is part of the
    output, so a run that lost an extension is distinguishable from one that never asked for it.
    """
    record.analysis.plugin_failures[name] = {
        "error": type(exc).__name__,
        "required": False,
    }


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


# ---------------------------------------------------------------------------
# Stage bookkeeping
# ---------------------------------------------------------------------------


def append_stage(record: CanonicalRecord, name: str, payload: dict[str, Any]) -> None:
    """Append one entry to the record's stage audit trail.

    The trail is append-only per stage: re-running a stage records a second
    entry rather than overwriting the first, so a retry stays visible.
    """
    existing = record.intermediate.stage_outputs.get(name)
    if isinstance(existing, list):
        history = existing
    elif existing is None:
        history = []
    else:
        # Older records may store one payload instead of a list of attempts.
        history = [existing]
    history.append(payload)
    record.intermediate.stage_outputs[name] = history


def now_iso() -> str:
    """UTC timestamp used for stage records."""
    return datetime.now(UTC).isoformat()


# ---------------------------------------------------------------------------
# Prompt envelope + model provenance
# ---------------------------------------------------------------------------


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


def project_config_sha256(context: PipelineContext) -> str:
    """Stable hash of the project configuration in force for this run."""
    if not context.project_config:
        return ""
    payload = json.dumps(context.project_config, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def codebook_revision_source(context: PipelineContext, entries: list[CodebookEntry]) -> str:
    """Name the quantity in ``codebook_revision`` so two runs can be compared honestly.

    A frozen run records the manifest's file SHA-256; a direct caller gets the content
    fingerprint of the supplied entries. Both are legitimate identifiers and they are
    not interchangeable, so the audit says which one it is holding.

    Lives here rather than in the stage sequence: the runner must stay thin
    orchestration (issue #303), and naming a provenance quantity is stage logic.
    """
    revision = context.codebook_revision
    if not revision:
        return "none"
    frozen = str(context.codebook_provenance.get("frozen_file_sha256") or "")
    if frozen and revision == frozen:
        return "run_manifest_file_sha256"
    if entries and revision == entries_fingerprint(entries):
        return "entries_content_fingerprint"
    return "supplied_by_caller"


def codebook_context_audit(
    context: PipelineContext,
    entries: list[CodebookEntry],
    *,
    revision_source: str = "",
) -> dict[str, Any]:
    """Describe the codebook a run received, including "nothing was selected".

    ``analysis.codebook_refs`` lists the labels *selected for that item*, so it is
    empty whenever no per-item selection ran -- as in the canonical
    path, where the whole codebook is supplied as context. An empty list therefore
    cannot be told from "the codebook stage never ran", which is why the corpus had
    no record of whether a codebook was in force at all (issue #459).

    ``revision_source`` says which quantity ``codebook_revision`` holds, because two
    identifiers are legitimate here and they are not comparable: the frozen file's
    SHA-256 (what the worker records) and the content fingerprint of the entries
    supplied to the prompt (what a direct caller gets). ``entries_sha256`` is always
    the second one, so a reader can compare runs even across the two.
    """
    payload: dict[str, Any] = {
        "created_at": now_iso(),
        "enabled": bool(entries),
        "selection_method": (
            "per_item_selection_not_run_whole_codebook_supplied_as_context"
            if entries
            else "no_codebook_entries_supplied"
        ),
        "evidence_role": "researcher_context",
        "entry_count": len(entries),
        "entries_sha256": entries_fingerprint(entries),
        "selected_entries": [],
        "codebook_refs_note": (
            "analysis.codebook_refs holds per-item selections only; "
            "an empty list here means selection did not run, not that the codebook was absent"
        ),
        "codebook_revision": context.codebook_revision,
        "codebook_revision_source": revision_source,
    }
    if context.codebook_provenance:
        payload["codebook"] = dict(context.codebook_provenance)
    return payload


def model_run_metadata(
    context: PipelineContext,
    response,
    prompt_meta: dict[str, Any],
    *,
    prompt_version: str,
    stage: str,
    prompt_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Provenance block attached to every model call.

    Carries the prompt identity/version, the revisions in force, and the
    effective stage set, so a stored result can be reproduced and audited.

    Since issue #372 it also carries the *effective* generation settings, their
    fingerprint, and the model-visible prompt size: a stored result can then be checked
    against the settings that produced it, and an over-budget prompt is recorded rather
    than guessed at.
    """
    provenance = response.provenance
    settings = effective_generation_settings(
        model=provenance.actual_model,
        options=effective_structured_options(),
        mode=provenance.actual_mode,
        prompt_version=prompt_version,
    )
    metadata = {
        **provenance.to_dict(),
        "prompt_version": prompt_version,
        "stage": stage,
        "config_revision": context.config_revision,
        "codebook_revision": context.codebook_revision,
        "codebook_provenance": dict(context.codebook_provenance),
        "context_revision": context.context_revision,
        "project_config_revision": context.project_config_revision,
        "project_config_sha256": project_config_sha256(context),
        "effective_analysis_stages": effective_stage_set(context),
        "generation_settings": settings,
        "generation_fingerprint": generation_fingerprint(
            model=provenance.actual_model,
            options=effective_structured_options(),
            mode=provenance.actual_mode,
            prompt_version=prompt_version,
        ),
        **prompt_meta,
    }
    if prompt_report is not None:
        metadata.update(
            {
                "prompt_chars": prompt_report.get("used", 0),
                "prompt_est_tokens": prompt_report.get("est_tokens", 0),
                "prompt_budget_chars": prompt_report.get("budget", 0),
                "prompt_truncated_sections": list(prompt_report.get("truncated") or []),
                "prompt_omitted_sections": list(prompt_report.get("omitted") or []),
            }
        )
    return metadata
