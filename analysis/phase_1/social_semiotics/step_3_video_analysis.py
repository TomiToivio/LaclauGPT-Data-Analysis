"""Step 3 — video analysis: describe the clip when the source has one (#675).

Input: the source item and the preprocess output. Output: a description of what the video shows.

This step skips itself for every source without a video file, which is most of AI26. It is separate from
step 2 because the two have different costs and different hardware: an image can be described anywhere, a
video model needs Roihu. Keeping them apart is what lets phase 1 run on Laskin without GPU dependencies
while the same package runs the video step on the cluster.

Approved methodological basis: Kress (2010), chapters 5–8; van Leeuwen (2005), chapters 5–12;
Moreno Barreneche (2023), chapters 3–6.
See METHODOLOGY.md for full citations and proposed prompt revisions (not active yet).
"""

from __future__ import annotations

from typing import Callable

from .models import SourceItem, StepResult, StepStatus

Analyze = Callable[[str, str], str]

PROMPT = """Describe this video for a social-semiotic analysis.

Say what happens: who appears and how they are shown, the setting, any spoken or written words you can
identify, and the sequence of events. Describe only what is observable. Do not infer political positions,
ideologies or intentions."""


def run(item: SourceItem, previous: dict, *, analyze: Analyze) -> StepResult:
    """Describe the video, or record why it was skipped."""
    if not item.has_video:
        return StepResult(step="video_analysis", status=StepStatus.SKIPPED, reason="no_video")

    description = analyze(PROMPT, item.video_path).strip()
    if not description:
        return StepResult(
            step="video_analysis",
            status=StepStatus.FAILED,
            error="the model returned no description for a video that exists",
        )
    return StepResult(
        step="video_analysis",
        status=StepStatus.DONE,
        output={"description": description, "video_path": item.video_path},
    )
