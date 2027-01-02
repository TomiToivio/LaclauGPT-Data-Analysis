"""Trace a result to its codebook, configured methods and actual model response."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry, entries_fingerprint
from ..llm.base import LLMResponse, effective_generation_settings, generation_fingerprint
from ..llm.structured_output import effective_structured_options
from .audit_trail import append_stage, now_iso
from .capabilities import effective_stage_set
from .run_context import PipelineContext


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


def prepare_codebook_context(
    record: CanonicalRecord, ctx: PipelineContext, entries: list[CodebookEntry]
) -> PipelineContext:
    """Record supplied codebook context and return the effective run context.

    This is provenance preparation, not per-item selection or source evidence.
    A supplied revision stays unchanged; direct callers without one receive the
    content fingerprint of their entries. The audit is written even when the
    supplied codebook is empty. The caller-owned context is not mutated.
    """
    revision_source = codebook_revision_source(ctx, entries)
    if not ctx.codebook_revision and entries:
        # The worker records the frozen revision; a direct caller does not. Record
        # what the prompt actually received instead of an empty string, so a stored
        # result can say which priors produced it (issue #459, item 1).
        revision = entries_fingerprint(entries)
        ctx = ctx.model_copy(
            update={
                "codebook_revision": revision,
                "codebook_provenance": ctx.codebook_provenance
                or {
                    "effective": {"sha256": revision, "entry_count": len(entries)},
                    "selection": "whole_codebook_as_context_no_per_item_selection",
                    "source": "entries_supplied_to_prompt",
                },
            }
        )
        revision_source = "entries_content_fingerprint"
    # Recorded unconditionally, even with no entries: "the codebook stage ran and
    # supplied nothing" is a different fact from "the stage never ran" (#459, item 2).
    append_stage(
        record,
        "phase1_codebook_context",
        codebook_context_audit(ctx, entries, revision_source=revision_source),
    )
    return ctx


def model_run_metadata(
    context: PipelineContext,
    response: LLMResponse,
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
