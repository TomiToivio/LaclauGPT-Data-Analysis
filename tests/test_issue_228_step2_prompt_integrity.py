"""#228: the Step 2 system prompt is the owner's text, and must stay identical in both copies.

The prompt exists twice on purpose: `system_prompts/step_2_video_analysis.md` is the editing
surface, and `FALLBACK_SYSTEM_PROMPT` is used only when that file is missing. Two copies that
silently diverge would make the analysed instrument depend on which one the runner happened to
load, so the drift is caught here rather than in a manuscript.

On 2026-12-08 the owner asked for the previous Step 2 prompt to be *restored*. It was verified
intact in this repository and in the sibling Multimodal-Analysis copy (identical text, 2856
characters); these tests keep it that way. The Taylor-based multimodal-transcription scheme
proposed for Task 1 of #228 is an **addition** to be agreed with the owner, not a replacement
for the methodological system prompt.
"""

from __future__ import annotations

import re
from pathlib import Path

from multimodality.step_2_video_analysis import (
    FALLBACK_SYSTEM_PROMPT,
    PROMPT_PATH,
    load_system_prompt,
)

#: Headings that make the prompt the instrument the manuscript describes.
#:
#: On 2026-12-10 the owner added three analytical sections — topics as signifier candidates, entities by
#: spaCy category, and targeted sentiment — and the owner's original keyframe and output sections moved
#: to 7 and 8 rather than keeping duplicate numbers. Their text is unchanged; only the numbering moved.
REQUIRED_SECTIONS = (
    "1. CHRONOLOGICAL DESCRIPTION",
    "2. MULTIMODAL MEANING-MAKING",
    "3. POLITICAL AND POPULIST COMMUNICATION",
    "4. KEY POLITICAL TOPICS AS SIGNIFIER CANDIDATES",
    "5. POLITICAL ENTITIES",
    "6. TARGETED SENTIMENT",
    "7. KEYFRAME SELECTION",
    "8. OUTPUT",
)

#: Lines whose loss would change what the model is asked to do, not merely how it is phrased.
REQUIRED_LINES = (
    "You are a political scientist specializing in Ernesto Laclau's theory of populism",
    "Gunther Kress's Multimodality (2010)",
    "The Social Semiotics of Populism (2023)",
    "Do not assume that the video is populist.",
    "Do not invent speech, sounds, events or visual details.",
    "Do not conduct a comprehensive Laclauian discourse analysis.",
)


def _normalise(text: str) -> str:
    """Collapse whitespace so a trailing space is not a failing test, and a lost line is."""
    return re.sub(r"\s+", " ", text).strip()


def test_the_prompt_file_exists_so_the_loader_does_not_fall_back_silently() -> None:
    assert Path(PROMPT_PATH).is_file(), f"missing editing surface: {PROMPT_PATH}"


def test_the_loaded_prompt_is_the_embedded_copy_verbatim() -> None:
    loaded = _normalise(load_system_prompt())
    embedded = _normalise(FALLBACK_SYSTEM_PROMPT)
    assert loaded == embedded, (
        "system_prompts/step_2_video_analysis.md and FALLBACK_SYSTEM_PROMPT have diverged; "
        "the analysed instrument would depend on which copy the runner loaded"
    )


def test_the_prompt_still_contains_every_section_and_the_negative_instructions() -> None:
    prompt = load_system_prompt()
    for section in REQUIRED_SECTIONS:
        assert section in prompt, f"section removed from the Step 2 prompt: {section}"
    for line in REQUIRED_LINES:
        assert line in prompt, f"instruction removed from the Step 2 prompt: {line}"


def test_the_prompt_still_fixes_the_study_and_the_theoretical_frame() -> None:
    """Without these, the prompt would describe a different study or a different frame."""
    prompt = load_system_prompt()
    assert "2027 Finnish parliamentary elections (FI27)" in prompt
    assert "FI27" in prompt
    assert "Laclau" in prompt and "multimodal social semiotics" in prompt
