"""Phase 1 pipeline: five steps, one source, resumable (#675).

    from social_semiotics import Phase1Store, SourceItem, run_phase_1

    store = Phase1Store("phase1.sqlite3")
    result = run_phase_1(SourceItem(source_id="…", project_id="ai26", text="…"), store, analyze=my_model)

The runner is deliberately a loop. Each step is a function that takes the source and what came before it and
returns a `StepResult`; the runner records every result and stops at the first failure, because the next
step's input is the previous step's output and continuing would produce an analysis of nothing.

Resuming is the same call: a step already `done` in the store is not run again. That is why a week of
Roihu time is not lost when the last step fails — fix it, call again, and only the missing work runs.

`analyze` is injected: `analyze(prompt, media) -> str`, where `media` is an image path, a video path or a
block of assembled source text. The pipeline knows no provider, endpoint or credential.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable

from . import (
    step_1_preprocess,
    step_2_multimodal_analysis,
    step_3_video_analysis,
    step_4_social_semiotics,
    step_5_postprocess,
)
from .models import STEPS, Phase1Result, SourceItem, StepResult, StepStatus
from .store import Phase1Store

Analyze = Callable[[str, str], str]
Extractor = Callable[[str], str]

# A recorded skip is valid evidence of an unavailable mode; an absent or failed
# checkpoint is not. The image and video steps are independent of each other.
PREREQUISITES = {
    "preprocess": (),
    "multimodal_analysis": ("preprocess",),
    "video_analysis": ("preprocess",),
    "social_semiotics": ("preprocess", "multimodal_analysis", "video_analysis"),
    "postprocess": ("social_semiotics",),
}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _media_descriptions(result: Phase1Result) -> dict[str, str]:
    """The media descriptions produced so far, labelled for the analysis step."""
    media: dict[str, str] = {}
    for step, label in (("multimodal_analysis", "image"), ("video_analysis", "video")):
        produced = result.step(step)
        if produced is not None and produced.done:
            media[label] = str(produced.output.get("description", ""))
    return media


def _run_step(
    name: str,
    item: SourceItem,
    result: Phase1Result,
    *,
    analyze: Analyze,
    extract_transcript: Extractor | None,
    extract_keyframe: Extractor | None,
    structured: bool = False,
) -> StepResult:
    """Dispatch one step. Every branch returns a `StepResult`; exceptions are the caller's to record."""
    if name == "preprocess":
        return step_1_preprocess.run(
            item, extract_transcript=extract_transcript, extract_keyframe=extract_keyframe
        )
    if name == "multimodal_analysis":
        return step_2_multimodal_analysis.run(
            item, _previous(result, "preprocess"), analyze=analyze
        )
    if name == "video_analysis":
        return step_3_video_analysis.run(item, _previous(result, "preprocess"), analyze=analyze)
    if name == "social_semiotics":
        previous = dict(_previous(result, "preprocess"))
        previous["media"] = _media_descriptions(result)
        return step_4_social_semiotics.run(item, previous, analyze=analyze, structured=structured)
    if name == "postprocess":
        previous = dict(_previous(result, "social_semiotics"))
        # Postprocess records what the analysis could and could not see, so the stored record carries its
        # own limitations instead of leaving them to be reconstructed from the step log.
        previous["modes"] = result.modes
        return step_5_postprocess.run(item, previous)
    raise ValueError(f"unknown step {name!r}")


def _previous(result: Phase1Result, step: str) -> dict:
    """The output of an earlier step, or an empty mapping when it did not run."""
    produced = result.step(step)
    return dict(produced.output) if produced is not None and produced.done else {}


def run_phase_1(
    item: SourceItem,
    store: Phase1Store,
    *,
    analyze: Analyze,
    extract_transcript: Extractor | None = None,
    extract_keyframe: Extractor | None = None,
    steps: tuple[str, ...] | None = None,
    structured: bool = False,
    now: Callable[[], str] = _now,
) -> Phase1Result:
    """Run the five steps for one source, skipping what is already done.

    A step that raises is recorded as `failed` with the exception's message and stops the run: the next
    step would otherwise analyse an empty input. The failure stays in the store, so a later call retries
    exactly that step.
    """
    order = STEPS if steps is None else steps
    if tuple(name for name in STEPS if name in order) != order:
        raise ValueError("steps must be unique known steps in pipeline order")
    result = store.results(item)
    for name in order:
        for prerequisite in PREREQUISITES[name]:
            checkpoint = result.step(prerequisite)
            if checkpoint is None or checkpoint.status is StepStatus.FAILED:
                raise ValueError(f"{name} requires a completed or skipped {prerequisite} step")
        if store.completed(item, name):
            continue
        try:
            outcome = _run_step(
                name,
                item,
                result,
                analyze=analyze,
                extract_transcript=extract_transcript,
                extract_keyframe=extract_keyframe,
                structured=structured,
            )
        except Exception as exc:  # noqa: BLE001 - a failed step is data, not a crash
            outcome = StepResult(
                step=name, status=StepStatus.FAILED, error=f"{type(exc).__name__}: {exc}"
            )
        store.save(item, outcome, updated_at=now())
        # Saving may invalidate downstream results; never keep stale outputs in memory.
        result = store.results(item)
        if outcome.status is StepStatus.FAILED:
            break
    return result
