"""Step 5 — postprocess: make the analysis checkable (#675).

Input: the social-semiotic analysis. Output: the same analysis split into a lead paragraph and sections,
with counts a reader can audit.

This step adds no meaning. Its job is to turn prose into something a researcher (and phase 2) can navigate
without re-reading the whole text, and to fail when the analysis is too thin to be useful — an empty or
one-line "analysis" of a long post is not a result, and passing it on silently would make phase 2 look
productive when it has nothing to read.
"""

from __future__ import annotations

import re

from .models import ALL_MODES, SourceItem, StepResult, StepStatus

#: An analysis shorter than this cannot describe a source item; it is a failure, not a short answer.
MIN_ANALYSIS_CHARS = 120

#: ``Genre and Format: the item is…`` — the prose form, and the one the tests were written against.
_SECTION = re.compile(r"^\s*(?:(?:[-*]|#{1,6})\s+)?([A-Z][^:\n]{2,60}):\s*(.*)$", re.S)
#: ``### Genre and Format`` followed by its body — the markdown form, which is what a real model
#: actually writes. The colon-only pattern silently produced ``sections: {}`` on a real document
#: whose analysis had three headings and a 5 130-character body (#675).
_HEADING = re.compile(r"^\s*#{1,6}\s+(?P<title>[^\n]{2,80})\s*\n(?P<body>.*)$", re.S)


def run(item: SourceItem, previous: dict) -> StepResult:
    """Split the analysis into a lead and named sections, and refuse an empty one."""
    analysis = str(previous.get("analysis") or "").strip()
    if not analysis:
        return StepResult(step="postprocess", status=StepStatus.SKIPPED, reason="no_analysis")
    if len(analysis) < MIN_ANALYSIS_CHARS:
        return StepResult(
            step="postprocess",
            status=StepStatus.FAILED,
            error=f"analysis is {len(analysis)} characters; at least {MIN_ANALYSIS_CHARS} are required",
        )

    paragraphs = [block.strip() for block in re.split(r"\n\s*\n", analysis) if block.strip()]
    sections: dict[str, str] = {}
    for paragraph in paragraphs:
        heading = _HEADING.match(paragraph)
        prose = _SECTION.match(paragraph) if heading is None else None
        found = heading or prose
        if found:
            title = (found.group("title") if heading else found.group(1)).strip()
            body = (found.group("body") if heading else found.group(2)).strip()
            if body:
                sections[title] = body

    # What the analysis could see. A record that does not say "no transcript, no video" invites a reader
    # to assume the analysis considered them, and the analysis cannot consider what was never extracted.
    observed_modes = previous.get("modes") or {}
    modes = {mode: bool(observed_modes.get(mode)) for mode in ALL_MODES}
    return StepResult(
        step="postprocess",
        status=StepStatus.DONE,
        output={
            "summary": paragraphs[0] if paragraphs else analysis,
            "sections": sections,
            "paragraphs": len(paragraphs),
            "characters": len(analysis),
            "modes_available": [mode for mode, present in modes.items() if present],
            "modes_unavailable": [mode for mode, present in modes.items() if not present],
        },
    )
