"""Step 4 — social semiotic analysis: the human-readable description (#675).

Input: the source text and whatever the media steps produced. Output: the analysis a researcher reads.

This is the step the package is named after, and its boundary is the one that matters: it describes
**representations, actors, events and meaning-making**, including political and ideological content, but it
does not perform Laclauian discourse analysis. No formations, no populist formula, no antagonism coding —
those belong to phase 2, which reads this output rather than repeating the description.

The prompt is stated in the module so a researcher can read exactly what the model is asked.

Approved methodological basis: Kress (2010), van Leeuwen (2005), and Moreno Barreneche (2023).
See METHODOLOGY.md for full citations and proposed prompt revisions (not active yet).
"""

from __future__ import annotations

from typing import Callable

from .models import SourceItem, StepResult, StepStatus

Analyze = Callable[[str, str], str]

PROMPT = """You are writing a social-semiotic description of one item of public discourse.

Describe:
- what the item represents and how (genre, format, visual style if any);
- the actors and groups it names or shows, and how they are positioned;
- the events, claims and demands it reports or makes;
- how meaning is made: which oppositions, metaphors, images and value-laden words do the work;
- any explicitly political or ideological content, described faithfully and without interpreting it
  through a theory.

Write in English, referring to original-language wording where it matters. Say plainly when something is
unclear or absent. Do not classify ideology, populism or discourse formations, and do not speculate about
intentions."""


def _sources_block(item: SourceItem, previous: dict, media: dict[str, str]) -> str:
    """Assemble the material the model describes, labelled so it cannot mistake one for another."""
    lines = [f"SOURCE TEXT ({item.language}):", str(previous.get("text") or "")]
    transcript = str(previous.get("transcript") or "")
    if transcript:
        lines += ["", "TRANSCRIPT:", transcript]
    for label, text in media.items():
        if text:
            lines += ["", f"{label.upper()} DESCRIPTION:", text]
    return "\n".join(lines)


def run(
    item: SourceItem, previous: dict, *, analyze: Analyze, structured: bool = False
) -> StepResult:
    """Produce the human-readable social-semiotic analysis."""
    text = str(previous.get("text") or "").strip()
    transcript = str(previous.get("transcript") or "").strip()
    media = previous.get("media", {})
    has_media_description = any(str(value).strip() for value in media.values())
    if not (text or transcript or has_media_description):
        return StepResult(step="social_semiotics", status=StepStatus.SKIPPED, reason="no_evidence")

    content = _sources_block(item, previous, media)
    if structured:
        from analysis.core_output import analyze_core

        output = analyze_core("multimodality", content, analyze)
        output.update(language=item.language, analysis_language="en")
        return StepResult(step="social_semiotics", status=StepStatus.DONE, output=output)
    analysis = analyze(PROMPT, content).strip()
    if not analysis:
        return StepResult(
            step="social_semiotics",
            status=StepStatus.FAILED,
            error="the model returned an empty analysis",
        )
    return StepResult(
        step="social_semiotics",
        status=StepStatus.DONE,
        # `language` is the SOURCE language (the item's); the analysis itself is written in English
        # because the prompt says so, and a record that stored `fi` beside an English analysis would
        # mislabel its own text as Finnish (#675).
        output={"analysis": analysis, "language": item.language, "analysis_language": "en"},
    )
