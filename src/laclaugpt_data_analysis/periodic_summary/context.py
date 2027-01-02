"""Turn stored periodic summaries into context items for later runs."""

from __future__ import annotations

from typing import Any

from ..context_runtime import ContextItem
from .models import PeriodicDiscourseSummary


def summary_context_item(
    summary: PeriodicDiscourseSummary,
    *,
    max_chars: int = 12_000,
) -> ContextItem:
    return ContextItem(
        kind="historical_summary_context",
        text=summary.context_text(max_chars=max_chars),
        source=summary.id,
        record_id=summary.id,
        trust="context_not_evidence",
        metadata={
            "sha256": summary.sha256,
            "window_start": summary.window_start.isoformat(),
            "window_end": summary.window_end.isoformat(),
            "scope": summary.scope.key,
        },
    )


def inject_summary_context(
    context: Any,
    summary: PeriodicDiscourseSummary,
    *,
    max_chars: int = 12_000,
) -> Any:
    provenance = {key: list(values) for key, values in getattr(context, "provenance", {}).items()}
    provenance.setdefault("periodic_summary_id", []).append(summary.id)
    provenance.setdefault("periodic_summary_sha256", []).append(summary.sha256)
    return context.model_copy(
        update={
            "situational_context": summary.context_text(max_chars=max_chars),
            "provenance": provenance,
        }
    )
