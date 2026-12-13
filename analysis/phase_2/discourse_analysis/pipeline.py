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
        result = StepResult(status=StepStatus.FAILED, error=type(exc).__name__)
    store.save(item, result, updated_at=(now or _now)())
    return result


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
