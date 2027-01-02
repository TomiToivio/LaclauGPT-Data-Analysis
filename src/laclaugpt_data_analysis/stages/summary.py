"""Stage 3 — summary: the descriptive first pass over the whole item.

Purpose
-------
Produce the item-level description that everything later depends on: what the
post says, what it appears to be about, which entities and topics it names, what
claims, demands and grievances it contains, and what futures it imagines. This
pass synthesises across the modalities available (text, caption, transcript,
visible text, frame descriptions).

Why it exists as its own step
-----------------------------
The theory stage must be able to rely on a description it did not itself write.
Separating them means:

* the description can be reviewed and corrected by a researcher independently of
  the interpretation;
* a theory-stage change cannot silently alter the description;
* a failed or truncated summary is visibly the summary's problem.

Scientific boundary
-------------------
Descriptive, not interpretive. This stage may name what is present; it may not
classify ideology, populism or discourse formations. `assert_preanalysis_boundary`
enforces that separation — it is the mechanism that keeps "what the item says"
distinct from "what we conclude from it".

Inputs
------
* `record` — enriched by preprocess and (when available) frame analysis.
* `context`, `codebook_entries`, `model`, `prompt_version`, `project_profile`.

Outputs
-------
* returns the summary proposal (the caller passes it to postprocess);
* writes `record.human_readable.summary / generated_at / markdown` — the
  researcher-facing description;
* stage output `multimodal_synthesis` with the full proposal, prompt provenance
  and model-run metadata;
* appends to `record.analysis.model_runs`.
"""

from __future__ import annotations

import json

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..llm.structured_output import chat_structured
from ..prompt_library import load_prompt, prompt_provenance
from ..social_semiotic import MultimodalSummaryProposal, assert_preanalysis_boundary
from .ai26_visual import visual_observations
from .prompt_map import phase1_preanalysis_prompt_ids
from .proposals import SummaryResult
from .shared import (
    PipelineContext,
    append_stage,
    envelope_for_stage,
    model_run_metadata,
    now_iso,
    render_prompt,
)


def _summary_markdown(proposal: MultimodalSummaryProposal) -> str:
    """Render the description a researcher reads in the dashboard/export.

    The markdown keeps the intermodal relations and the model's own stated
    limitations, so a reader sees what the description was based on and where it
    may be weak — rather than only the fluent final sentence.
    """
    parts = [
        "# Multimodal social-semiotic pre-analysis",
        proposal.cross_modal_synthesis or proposal.narrative or proposal.summary,
    ]
    if proposal.intermodal_relations:
        relations = "\n".join(
            f"- {item.relation_type}: {item.description}" for item in proposal.intermodal_relations
        )
        parts.extend(("## Intermodal relations", relations))
    if proposal.limitations:
        parts.extend(("## Limitations", "\n".join(f"- {x}" for x in proposal.limitations)))
    return "\n\n".join(part for part in parts if part).strip()


def summarize_record(
    record: CanonicalRecord,
    *,
    provider,
    context: PipelineContext,
    codebook_entries: list[CodebookEntry],
    model: str,
    prompt_version: str,
    project_profile: str,
    allow_cloud_fallback: bool | None,
) -> SummaryResult:
    """Run the descriptive pass and store it as the record's summary."""
    from ..tiktok_pilot import check_record

    check_record(record)
    system_id, task_id = phase1_preanalysis_prompt_ids("summary")
    system_resource = load_prompt(system_id, version="v2")
    # AI26 uses the newer verbatim-evidence instruction; other profiles retain v2.
    task_version = "v3" if project_profile.casefold() == "ai26" else "v2"
    task_resource = load_prompt(task_id, version=task_version)
    rendered_task = task_resource.render(
        project_note=f"{project_profile.upper()} source context only; remain descriptive."
    )
    envelope = envelope_for_stage(
        record,
        context,
        task=rendered_task.text,
        codebook_entries=codebook_entries,
        prompt_version=prompt_version,
    )
    observations = visual_observations(record)
    if observations:
        # Pixel observations are provisional previous analysis, not source quotations.
        envelope.previous_analysis.text = (
            "Provisional visual observations from sampled pixels:\n"
            + json.dumps(observations, ensure_ascii=False)
            + "\n"
            + envelope.previous_analysis.text
        )
    user_prompt, prompt_report = render_prompt(envelope, stage="social_semiotic_summary")
    proposal, response = chat_structured(
        provider,
        MultimodalSummaryProposal,
        model=model,
        system_prompt=system_resource.text,
        user_prompt=user_prompt,
        allow_cloud_fallback=allow_cloud_fallback,
    )
    # Check the descriptive boundary before the record is changed.
    description = proposal.model_dump(mode="json")
    assert_preanalysis_boundary(description)

    prompt_meta = prompt_provenance(system_resource, task_resource, rendered=rendered_task)
    run_meta = model_run_metadata(
        context,
        response,
        prompt_meta,
        prompt_version=prompt_version,
        stage="social_semiotic_summary",
        prompt_report=prompt_report,
    )

    now = now_iso()
    record.human_readable.summary = proposal.summary
    record.human_readable.generated_at = now
    record.human_readable.markdown = _summary_markdown(proposal)
    record.analysis.model_runs.append(run_meta)
    append_stage(
        record,
        "multimodal_synthesis",
        {
            "created_at": now,
            "prompt_version": prompt_version,
            **prompt_meta,
            "context_provenance": envelope.provenance_snapshot(),
            "prompt_budget": prompt_report,
            "proposal": description,
            "model_run": run_meta,
        },
    )
    return proposal
