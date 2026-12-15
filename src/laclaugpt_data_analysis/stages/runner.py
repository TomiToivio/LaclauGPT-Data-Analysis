"""Pipeline runner: the thin orchestration that sequences the pipeline.

This is the file to read first. It says, in order, what happens to one post:

    source record
      -> preprocess            (extract ASR/OCR/frames/translations)
      -> frame analysis        (only when usable visual media exists)
      -> summary               (descriptive first pass)
      -> laclau               (Laclau/Mouffe discourse analysis)
      -> postprocess           (write the canonical analysis record)
      -> discourse graph       (project for export/dashboard)

Everything here is sequencing, routing, and error handling. It deliberately
contains no research logic: each step lives in its own module next to this one,
so a researcher can read the science without reading the plumbing.

AI26 frame and temporal video observations require separate explicit opt-ins.
"""

from __future__ import annotations

from datetime import UTC, datetime

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry, entries_fingerprint
from ..evidence_gate import apply_evidence_gate, evidence_gate_enabled
from ..modality_routing import (
    build_modality_plan,
    ensure_still_image_frames,
    legacy_multimodal_projection,
)
from ..roihu_profile import model_for
from .evidence import evidence_ids as _evidence_ids_impl
from .evidence_gate import abstain_without_source_evidence
from .frame import analyze_frames
from .graph import build_discourse_graph
from .laclau import discourse_analysis
from .postprocess import postprocess_record
from .preprocess import preprocess_record
from .proposals import DiscourseProposal
from .shared import (
    GraphSink,
    PipelineContext,
    Preprocessor,
    VectorSink,
    append_stage,
    codebook_context_audit,
    codebook_revision_source,
    enabled,
    now_iso,
    record_plugin_failure,
    validate_project_analysis_config,
)
from .summary import summarize_record


def run_canonical_pipeline(
    record: CanonicalRecord,
    *,
    provider,
    context: PipelineContext | None = None,
    codebook_entries: list[CodebookEntry] | None = None,
    preprocessor: Preprocessor | None = None,
    graph_sink: GraphSink | None = None,
    vector_sink: VectorSink | None = None,
    model: str = "auto",
    project_profile: str = "generic",
    prompt_version: str = "canonical-pipeline-v1",
    allow_cloud_fallback: bool | None = None,
    require_resolving_evidence: bool | None = None,
) -> CanonicalRecord:
    """Run the default analysis pipeline on one canonical record in place.

    `require_resolving_evidence` switches the evidence gate (#460): when true, a coded object or
    relation is stored only if one of its evidence spans resolves in the source text. `None` reads
    `LACLAUGPT_AI26_REQUIRE_EVIDENCE`, and the gate is off when that is unset.
    """
    from ..tiktok_pilot import check_record

    check_record(record)
    ctx = context or PipelineContext()
    ai26 = project_profile.casefold() == "ai26"
    if ai26:
        validate_project_analysis_config(ctx)
    entries = codebook_entries or []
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
    record.analysis.started_at = record.analysis.started_at or datetime.now(UTC)

    # 1. Enrich: derived inputs (ASR, OCR, frames, translations).
    from .video import media_enabled

    # AI26 only extracts media when explicitly enabled. Other profiles retain
    # their existing preprocessor behavior.
    if ai26 and not media_enabled(ctx):
        preprocess_record(record)
    else:
        preprocess_record(record, preprocessor=preprocessor)

    # 2. Decide modality routing from what the record actually carries. Frames are
    #    materialised first so a video-only record can still reach the visual path.
    if ai26:
        from .ai26_visual import observe_ai26_media

        observe_ai26_media(record, provider, model, ctx, entries)
    else:
        ensure_still_image_frames(record)
    plan = build_modality_plan(record)
    append_stage(record, "modality_plan", {"created_at": now_iso(), **plan.audit()})

    if not ai26 and plan.needs_frame_analysis:
        # Import the image-capable adapter lazily. Text/audio-only records never
        # need multimodal dependencies or a vision-capable provider wrapper.
        from ..llm.multimodal import FrameAwareProvider

        frame_provider = FrameAwareProvider(
            provider,
            record.content.frames,
            record.content.media_references,
        )
        analyze_frames(
            record,
            provider=frame_provider,
            context=ctx,
            codebook_entries=entries,
            model=model,
            prompt_version=f"{prompt_version}:frame",
            project_profile=project_profile,
            allow_cloud_fallback=allow_cloud_fallback,
        )
        append_stage(record, "multimodal_visibility", frame_provider.audit())
    elif not ai26:
        append_stage(
            record,
            "frame_analysis_skipped",
            {
                "created_at": now_iso(),
                "reason": "no_materialized_image_or_video_frames",
                "status": "not_applicable",
                "applicability": (
                    "media_declared_but_unmaterialized"
                    if record.content.media_references
                    else "no_media_declared"
                ),
                "modality_plan": plan.audit(),
            },
        )

    # 3. Descriptive pass over the whole item, then 4. the theory stage.
    #    Evidence-first gate: an item with no materialised text, transcript, OCR or
    #    frame description is abstained before the model is asked at all (#451).
    if abstain_without_source_evidence(record, stage="runner"):
        append_stage(
            record,
            "pipeline_abstained",
            {
                "created_at": now_iso(),
                "skipped_stages": ["summary", "discourse", "postprocess", "discourse_graph"],
                "reason": "no_source_evidence",
            },
        )
        return record

    summary = summarize_record(
        record,
        provider=provider,
        context=ctx,
        codebook_entries=entries,
        model=model_for("summary", model),
        prompt_version=f"{prompt_version}:summary",
        project_profile=project_profile,
        allow_cloud_fallback=allow_cloud_fallback,
    )
    # AI26 can disable interpretation while retaining the descriptive summary.
    if enabled(ctx, "laclau") or not ai26:
        discourse = discourse_analysis(
            record,
            provider=provider,
            context=ctx,
            codebook_entries=entries,
            model=model_for("discourse", model),
            prompt_version=f"{prompt_version}:discourse",
            project_profile=project_profile,
            allow_cloud_fallback=allow_cloud_fallback,
        )
    else:
        discourse = DiscourseProposal()

    # 5. Write the canonical analysis record.
    postprocess_record(record, summary, discourse, ctx)
    record.legacy["multimodal_compatibility"] = legacy_multimodal_projection(record)

    # Optional methods run only after the canonical analysis. Preserve the
    # existing precedence: critical AI takes priority over DNA statement coding.
    # #949/#380: an extension is opt-in, and neither its absence nor its failure may block the
    # canonical core. The calls are therefore isolated: a raising plugin is recorded in
    # `analysis.plugin_failures` and the run continues with its Phase 0-2 result intact. Without
    # this guard the whole document failed because an optional method did.
    if enabled(ctx, "critical_ai", default=False):
        from ..critical_ai import run_optional_critical_ai

        try:
            run_optional_critical_ai(
                record,
                provider=provider,
                context=ctx,
                codebook_entries=entries,
                model=model,
                allow_cloud_fallback=allow_cloud_fallback,
            )
        except Exception as exc:  # noqa: BLE001 - isolation is the point
            record_plugin_failure(record, "critical_ai", exc)
    elif enabled(ctx, "dna_statement_coding", default=False):
        from ..dna_statement_coding import run_optional_dna_statement_coding

        try:
            run_optional_dna_statement_coding(
                record,
                provider=provider,
                context=ctx,
                codebook_entries=entries,
                model=model_for("dna", model),
                allow_cloud_fallback=allow_cloud_fallback,
            )
        except Exception as exc:  # noqa: BLE001 - isolation is the point
            record_plugin_failure(record, "dna_statement_coding", exc)

    # 6. Project and persist.
    #    The evidence gate runs before projection so that the graph, the sinks and the stored
    #    record all see the same set of coded items (#460). It is off unless asked for: turning it
    #    on changes what the instrument emits, which is a decision recorded in
    #    docs/AI26_OPEN_DECISIONS.md, not a default.
    if evidence_gate_enabled(require_resolving_evidence):
        gate_report = apply_evidence_gate(record)
        append_stage(record, "evidence_gate", {"created_at": now_iso(), **gate_report})
    graph = build_discourse_graph(record)
    append_stage(record, "discourse_graph", graph)
    if graph_sink:
        graph_sink.write_graph(record.source_url, graph)
    if vector_sink:
        vector_sink.upsert(
            record.source_url,
            record.human_readable.markdown or record.content.text,
            {"source_url": record.source_url, "project_profile": project_profile},
        )
    return record


# Re-exported so callers of the old monolith keep one import path, and so the
# facade's `_evidence_ids` IS this function rather than a wrapper around it.
evidence_ids = _evidence_ids_impl
