"""Stage 2 — frame: per-image / per-frame multimodal evidence analysis.

Purpose
-------
When a record carries usable visual material (materialised images, or frames
extracted from video), describe each frame as *evidence*: what is visible, what
text appears in it, what is happening. Run once per frame.

Why this stage is separate from the summary
-------------------------------------------
A frame is analysed on its own, then the summary synthesises across frames and
text. Collapsing the two would let a single image's interpretation silently
become the item-level description, and would make a per-frame retry impossible.

AI26 enters this stage only after explicit media opt-in; other profiles retain
their existing routing. See `stages/runner.py`.

Scientific boundary
-------------------
Descriptive only. `assert_preanalysis_boundary` enforces this: the frame prompt
must not perform theory-specific classification (ideology, populism, discourse
formations). That work belongs to the discourse stage, and keeping it out here
prevents early description from hardening into a finding.

Inputs
------
* `record` with `record.content.frames` populated;
* `provider` — a frame-capable model wrapper (the runner supplies one that can
  actually see the images);
* `context`, `codebook_entries`, `model`, `prompt_version`, `project_profile`.

Outputs
-------
* `record.intermediate.frame_analysis` — one entry per frame, carrying the
  proposal, the prompt provenance and the model-run metadata;
* `record.analysis.model_runs` — appended per frame;
* stage output `frame_analysis_skipped` when there was nothing visual to analyse.
"""

from __future__ import annotations

from datetime import UTC, datetime

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..llm.structured_output import chat_structured
from ..prompt_library import load_prompt, prompt_provenance
from ..social_semiotic import MultimodalFrameProposal, assert_preanalysis_boundary
from .prompt_map import phase1_preanalysis_prompt_ids
from .shared import (
    PipelineContext,
    append_stage,
    envelope_for_stage,
    model_run_metadata,
    render_prompt,
)


def analyze_frames(
    record: CanonicalRecord,
    *,
    provider,
    context: PipelineContext,
    codebook_entries: list[CodebookEntry],
    model: str,
    prompt_version: str,
    project_profile: str,
    allow_cloud_fallback: bool | None,
) -> CanonicalRecord:
    """Describe usable frames and retain their prompt and model provenance.

    AI26 replaces previous frame observations on rerun, but keeps past model
    runs for auditing. Missing local pixels are recorded, not interpreted.
    """
    from ..tiktok_pilot import check_record

    check_record(record)
    if not record.content.frames:
        append_stage(
            record,
            "frame_analysis_skipped",
            {
                "created_at": datetime.now(UTC).isoformat(),
                "reason": "text_only_or_no_extracted_frames",
                "status": "not_applicable",
                "applicability": "media_declared_but_no_frames",
            },
        )
        return record

    # Canonical visual units activate this stage; text-only records returned above.
    system_id, task_id = phase1_preanalysis_prompt_ids("frame")
    system_resource = load_prompt(system_id, version="v2")
    task_resource = load_prompt(task_id, version="v2")

    is_ai26 = project_profile.casefold() == "ai26"
    if is_ai26:
        # Replace the current evidence, not the historical model-run provenance.
        record.intermediate.frame_analysis.clear()

    for frame in record.content.frames:
        # A reference to a frame is not itself visual evidence.
        if is_ai26 and not getattr(provider, "has_local_frame", lambda _: False)(frame.id):
            append_stage(
                record,
                "frame_analysis_skipped",
                {
                    "frame_id": frame.id,
                    "status": "missing_media",
                    "reason": "no_local_frame_pixels",
                },
            )
            continue
        # Describe each frame independently before the item-level synthesis.
        rendered_task = task_resource.render(
            frame_id=frame.id,
            timestamp_seconds=frame.timestamp_seconds,
            project_note=f"{project_profile.upper()} source context only; remain descriptive.",
        )
        envelope = envelope_for_stage(
            record,
            context,
            task=rendered_task.text,
            codebook_entries=codebook_entries,
            prompt_version=prompt_version,
        )
        user_prompt, prompt_report = render_prompt(envelope, stage="social_semiotic_frame")
        proposal, response = chat_structured(
            provider,
            MultimodalFrameProposal,
            model=model,
            system_prompt=system_resource.text,
            user_prompt=user_prompt,
            allow_cloud_fallback=allow_cloud_fallback,
        )
        # Validate before saving: early description must not become interpretation.
        analysis = proposal.model_dump(mode="json")
        assert_preanalysis_boundary(analysis)

        prompt_meta = prompt_provenance(system_resource, task_resource, rendered=rendered_task)
        run_meta = model_run_metadata(
            context,
            response,
            prompt_meta,
            prompt_version=prompt_version,
            stage="social_semiotic_frame",
            prompt_report=prompt_report,
        )
        record.intermediate.frame_analysis.append(
            {
                "frame_id": frame.id,
                "timestamp_seconds": frame.timestamp_seconds,
                "analysis": analysis,
                "prompt_version": prompt_version,
                **prompt_meta,
                "context_provenance": envelope.provenance_snapshot(),
                "prompt_budget": prompt_report,
                "model_run": run_meta,
            }
        )
        record.analysis.model_runs.append(run_meta)
    return record
