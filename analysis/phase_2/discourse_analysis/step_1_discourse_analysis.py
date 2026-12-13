"""Phase 2, step 1 — Laclauian discourse analysis (#675).

This is the step that puts the Laclau into LaclauGPT. It reads the descriptive
social-semiotic analysis produced by phase 1 and asks a text model to analyse
the same item exclusively through Laclau and Mouffe.

The framework is applied to every political item, not to a subset that has
already been classified as populist. There is no populist/non-populist gate and
no ideology classifier here; the concepts are analytical lenses, not verdicts.
This universal application is the consensus of Tomi Toivio and Emilia Palonen.
See METHODOLOGY.md for the theoretical boundary.

This module is intentionally not connected to the production pipeline yet. It
is a small, independently testable package on the development branch.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Callable

from .models import Phase1Handoff, StepResult, StepStatus

Analyze = Callable[[str, str], str]

PROMPT_VERSION = "phase2-discourse-draft-v2"
PROMPT_ID = "phase2.discourse.system"
PROMPT_PATH = Path(__file__).with_name("system_prompt_v2.md")
PROMPT = PROMPT_PATH.read_text(encoding="utf-8")
PROMPT_SHA256 = sha256(PROMPT.encode("utf-8")).hexdigest()


def _evidence(item: Phase1Handoff) -> str:
    """Assemble only what phase 1 actually produced, labelled by source."""
    parts = [
        f"SOURCE ID: {item.source_id}",
        "PHASE 1 SOCIAL-SEMIOTIC ANALYSIS:",
        item.social_semiotics.strip(),
    ]
    if item.text.strip():
        parts += ["", "SOURCE TEXT:", item.text.strip()]
    for label, value in (
        ("TRANSCRIPT", item.transcript),
        ("IMAGE DESCRIPTION (GENERATED)", item.image_description),
        ("VIDEO DESCRIPTION (GENERATED)", item.video_description),
    ):
        if value.strip():
            parts += ["", label + ":", value.strip()]
    if item.modes_available:
        parts += ["", "MODES AVAILABLE IN PHASE 1: " + ", ".join(item.modes_available)]
    return "\n".join(parts)


def run(item: Phase1Handoff, *, analyze: Analyze, structured: bool = False) -> StepResult:
    """Run the one phase-2 analysis step for a phase-1 result."""
    if not item.social_semiotics.strip():
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.SKIPPED,
            reason="no_phase1_analysis",
        )

    if structured:
        from analysis.core_output import analyze_core

        output = analyze_core("discourse_theory", _evidence(item), analyze)
        output["evidence_modes"] = list(item.modes_available)
        return StepResult(step="discourse_analysis", status=StepStatus.DONE, output=output)
    analysis = analyze(PROMPT, _evidence(item)).strip()
    if not analysis:
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.FAILED,
            error="the model returned an empty discourse analysis",
        )
    if len(analysis) < 120:
        return StepResult(
            step="discourse_analysis",
            status=StepStatus.FAILED,
            error=f"analysis is {len(analysis)} characters; at least 120 are required",
        )
    return StepResult(
        step="discourse_analysis",
        status=StepStatus.DONE,
        output={
            "analysis": analysis,
            "prompt_version": PROMPT_VERSION,
            "prompt_id": PROMPT_ID,
            "prompt_sha256": PROMPT_SHA256,
            "prompt_path": f"analysis/phase_2/discourse_analysis/{PROMPT_PATH.name}",
            "evidence_modes": list(item.modes_available),
        },
    )
