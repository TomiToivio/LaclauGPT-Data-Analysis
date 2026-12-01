"""The prompt documents must not drift from the prompts that run (#675).

`analysis/prompts/PHASE_1_PROMPTS.md` and `PHASE_2_PROMPTS.md` quote prompts verbatim and print their
digests. A hand-maintained document of that kind becomes false at the first prompt edit — and the failure is
silent, because a stale quote still reads like a description of the system.

So the documents are generated (`analysis/prompts/generate_prompt_docs.py`) and this test recomputes every
digest from the source. If a prompt changes without the document being regenerated, this fails.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics import (  # noqa: E402
    review_prompts,
    step_2_multimodal_analysis,
    step_3_video_analysis,
    step_4_social_semiotics,
)

REPO = Path(__file__).resolve().parents[3]
PROMPTS = REPO / "analysis" / "prompts"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def test_phase_1_document_quotes_the_active_prompts_verbatim():
    document = (PROMPTS / "PHASE_1_PROMPTS.md").read_text(encoding="utf-8")

    for prompt in (
        step_2_multimodal_analysis.PROMPT,
        step_3_video_analysis.PROMPT,
        step_4_social_semiotics.PROMPT,
    ):
        assert digest(prompt) in document, (
            f"digest {digest(prompt)} is missing from PHASE_1_PROMPTS.md"
        )
        first_line = prompt.strip().splitlines()[0]
        assert first_line in document, f"{first_line!r} is quoted in no block of PHASE_1_PROMPTS.md"


def test_phase_1_document_quotes_the_candidate_prompts():
    document = (PROMPTS / "PHASE_1_PROMPTS.md").read_text(encoding="utf-8")

    for prompt in (
        review_prompts.COMMON,
        review_prompts.IMAGE,
        review_prompts.VIDEO,
        review_prompts.SYNTHESIS,
    ):
        assert digest(prompt) in document, (
            "a candidate prompt changed without regenerating the document"
        )


def test_phase_2_document_quotes_both_versions():
    document = (PROMPTS / "PHASE_2_PROMPTS.md").read_text(encoding="utf-8")
    package = REPO / "analysis" / "phase_2" / "discourse_analysis"

    for name in ("system_prompt_v1.md", "system_prompt_v2.md"):
        text = (package / name).read_text(encoding="utf-8")
        assert digest(text) in document, f"{name} changed without regenerating PHASE_2_PROMPTS.md"


def test_the_phase_2_code_reads_the_prompt_the_document_calls_active():
    """If the active prompt file changes, the document must call the new one active."""
    from analysis.phase_2.discourse_analysis import step_1_discourse_analysis as step

    assert step.PROMPT_PATH.name == "system_prompt_v2.md"
    document = (PROMPTS / "PHASE_2_PROMPTS.md").read_text(encoding="utf-8")
    assert "system_prompt_v2.md" in document.split("## v2 — verbatim")[0]
