"""Optional LLM narrative synthesis over already-computed periodic aggregates."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from ..llm.structured_output import chat_structured
from ..prompt_library import load_prompt, prompt_provenance
from .models import NarrativeProposal, PeriodicDiscourseSummary


def synthesize_narrative(
    summary: PeriodicDiscourseSummary,
    *,
    provider: Any,
    model: str,
    project_context: str = "",
    history: Sequence[PeriodicDiscourseSummary] = (),
    allow_cloud_fallback: bool | None = None,
    max_chars: int = 20_000,
) -> PeriodicDiscourseSummary:
    system_resource = load_prompt("laclau.system", version="v1")
    task_resource = load_prompt("periodic_summary.narrative", version="v1")
    rendered = task_resource.render(
        project_context=project_context or "(none supplied)",
        current_aggregates=json.dumps(
            summary.statistics.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
        ),
        previous_context=json.dumps(
            [
                {
                    "id": item.id,
                    "window_start": item.window_start.isoformat(),
                    "window_end": item.window_end.isoformat(),
                    "scope": item.scope.key,
                    "statistics": item.statistics.model_dump(mode="json"),
                }
                for item in history
            ],
            ensure_ascii=False,
            sort_keys=True,
        ),
    )
    proposal, response = chat_structured(
        provider,
        NarrativeProposal,
        model=model,
        system_prompt=system_resource.text,
        user_prompt=rendered.text,
        allow_cloud_fallback=allow_cloud_fallback,
    )
    prompt_meta = prompt_provenance(system_resource, task_resource, rendered=rendered)
    copy = summary.model_copy(deep=True)
    copy.narrative = (proposal.markdown.strip() or summary.narrative)[:max_chars]
    copy.provenance = {
        **copy.provenance,
        "narrative_model": response.provenance.to_dict(),
        **prompt_meta,
        "history_context_ids": [item.id for item in history],
    }
    return copy
