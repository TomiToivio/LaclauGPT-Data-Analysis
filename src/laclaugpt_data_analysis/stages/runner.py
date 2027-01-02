"""Pipeline runner: the thin orchestration that sequences the pipeline.

This is the file to read first. It says, in order, what happens to one post:

    source record
      -> codebook context      (audit the supplied researcher context)
      -> preprocess            (extract ASR/OCR/frames/translations)
      -> frame analysis        (only when usable visual media exists)
      -> source-evidence check (abstain when absent)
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
from ..codebooks import CodebookEntry
from ..codebooks import entries_fingerprint as entries_fingerprint
from ..evidence_gate import apply_evidence_gate, evidence_gate_enabled
from ..llm.base import LLMProvider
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
from .optional import run_optional_stages
from .postprocess import postprocess_record
from .preprocess import preprocess_record
from .proposals import DiscourseProposal
from .run_provenance import prepare_codebook_context
from .shared import (
    GraphSink,
    PipelineContext,
    Preprocessor,
    VectorSink,
    append_stage,
    enabled,
    now_iso,
    validate_project_analysis_config,
)
from .shared import codebook_context_audit as codebook_context_audit
from .shared import codebook_revision_source as codebook_revision_source
from .summary import summarize_record


def _project_and_persist(
    record: CanonicalRecord,
    *,
    project_profile: str,
    graph_sink: GraphSink | None,
    vector_sink: VectorSink | None,
    require_resolving_evidence: bool | None,
) -> None:
    """Gate, project and persist one analysed record.

    The evidence gate (#460) runs before projection so the graph, the sinks and the stored record
    all see the same set of coded items; it is off unless asked for.
    """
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


def _route_and_analyze_frames(
    record: CanonicalRecord,
    *,
    provider: LLMProvider,
    ctx: PipelineContext,
    entries: list[CodebookEntry],
    model: str,
    prompt_version: str,
    project_profile: str,
    allow_cloud_fallback: bool | None,
    ai26: bool,
) -> None:
    """Decide the modality route from the materialised record and run the frame stage when needed."""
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


def run_canonical_pipeline(
    record: CanonicalRecord,
    *,
    provider: LLMProvider,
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
    ctx = prepare_codebook_context(record, ctx, entries)
    record.analysis.started_at = record.analysis.started_at or datetime.now(UTC)

    # 1. Enrich: derived inputs (ASR, OCR, frames, translations).
    from .video import media_enabled

    # AI26 only extracts media when explicitly enabled. Other profiles retain
    # their existing preprocessor behavior.
    if ai26 and not media_enabled(ctx):
        preprocess_record(record)
    else:
        preprocess_record(record, preprocessor=preprocessor)

    _route_and_analyze_frames(
        record,
        provider=provider,
        ctx=ctx,
        entries=entries,
        model=model,
        prompt_version=prompt_version,
        project_profile=project_profile,
        allow_cloud_fallback=allow_cloud_fallback,
        ai26=ai26,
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
    if "multimodal_compatibility" not in record.legacy:
        record.legacy["multimodal_compatibility"] = legacy_multimodal_projection(record)

    # Explicit optional methods share one isolated dispatcher with the contextual runner.
    run_optional_stages(
        record,
        provider=provider,
        ctx=ctx,
        entries=entries,
        model=model,
        model_for=model_for,
        allow_cloud_fallback=allow_cloud_fallback,
    )

    _project_and_persist(
        record,
        project_profile=project_profile,
        graph_sink=graph_sink,
        vector_sink=vector_sink,
        require_resolving_evidence=require_resolving_evidence,
    )
    return record


# Re-exported so callers of the old monolith keep one import path, and so the
# facade's `_evidence_ids` IS this function rather than a wrapper around it.
evidence_ids = _evidence_ids_impl
