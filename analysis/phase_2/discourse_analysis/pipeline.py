"""Run the phase-2 discourse step for one phase-1 result (#675)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable

from . import step_1_discourse_analysis
from .models import Phase1Handoff, StepResult, StepStatus
from .store import DiscourseStore

Analyze = Callable[[str, str], str]


def run_phase_2(
    item: Phase1Handoff,
    store: DiscourseStore,
    *,
    analyze: Analyze,
    now: Callable[[], str] | None = None,
    structured: bool = False,
) -> StepResult:
    """Run the single phase-2 step, unless it already completed for this source."""
    step = "discourse_analysis"
    if store.completed(item, step):
        return StepResult(step=step, status=StepStatus.SKIPPED, reason="already_completed")
    try:
        result = step_1_discourse_analysis.run(item, analyze=analyze, structured=structured)
    except Exception as exc:  # noqa: BLE001 - persist the failure for retry
        # Keep the adapter's message, as phase 1 does: the analytics adapter raises
        # readable diagnostics for a cut reply ("Model response truncated at
        # max_tokens=...") and for an empty one, and the class alone replaced them
        # with a bare "ValueError" that no operator could act on.
        result = StepResult(status=StepStatus.FAILED, error=f"{type(exc).__name__}: {exc}")
    store.save(item, result, updated_at=(now or _now)())
    return result


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
