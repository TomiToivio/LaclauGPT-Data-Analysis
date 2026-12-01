"""Step 1 — preprocess: what the rest of phase 1 works from (#675).

Input: one `SourceItem`. Output: the source text as it will be read, whether media exists, and a keyframe
for video sources when one can be produced.

Two decisions worth stating:

* **The source's own words are copied, never rewritten.** Titles and body text are joined, whitespace is
  collapsed for readability, and that is all. Every later step may add to this text; none may replace it,
  because evidence is checked against what the source said.
* **Media extraction is a dependency, not a step.** Probes for a transcript or a keyframe are injected
  callables. When they are absent the step records `has_keyframe: false` rather than pretending — AI26 is
  text-first, and a phase-1 run on Laskin must not require ffmpeg or whisper to work.
"""

from __future__ import annotations

import re
from typing import Callable

from .models import SourceItem, StepResult, StepStatus

#: Injected probes: give a path, return the result or "" when the dependency is unavailable.
Extractor = Callable[[str], str]

_WHITESPACE = re.compile(r"\s+")


def run(
    item: SourceItem,
    *,
    extract_transcript: Extractor | None = None,
    extract_keyframe: Extractor | None = None,
) -> StepResult:
    """Prepare the text and any available media for the following steps."""
    body = _WHITESPACE.sub(" ", f"{item.title} {item.text}").strip()
    if not body and not item.has_image and not item.has_video:
        return StepResult(
            step="preprocess",
            status=StepStatus.SKIPPED,
            reason="no_text",
        )

    transcript = ""
    if item.has_video and extract_transcript is not None:
        transcript = extract_transcript(item.video_path).strip()

    keyframe = ""
    if item.has_video and extract_keyframe is not None:
        keyframe = extract_keyframe(item.video_path).strip()

    # Prefer the extracted video frame, otherwise use the supplied still image.
    image_for_analysis = keyframe or item.image_path

    return StepResult(
        step="preprocess",
        status=StepStatus.DONE,
        output={
            "text": body,
            "language": item.language,
            "transcript": transcript,
            "keyframe_path": image_for_analysis,
            "has_transcript": bool(transcript),
            "has_keyframe": bool(image_for_analysis),
        },
    )
