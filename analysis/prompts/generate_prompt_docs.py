"""Generate the prompt reference documents from the code that runs (#675).

The prompts are copied out of their source rather than retyped, and each carries the SHA-256 of the text
that was copied. A document that quotes a prompt by hand is a document that will, eventually, quote a prompt
that no longer exists; a test recomputes these digests from the source and fails when one drifts.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACKAGE_1 = REPO / "analysis" / "phase_1" / "social_semiotics"
PACKAGE_2 = REPO / "analysis" / "phase_2" / "discourse_analysis"
OUT = REPO / "analysis" / "prompts"

sys.path.insert(0, str(REPO / "analysis" / "phase_1"))
sys.path.insert(0, str(REPO / "analysis" / "phase_2" / ".."))
sys.path.insert(0, str(REPO))


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def full_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fence(text: str, lang: str = "text") -> str:
    # Prompts never contain a triple backtick, but assert it rather than emit a broken document.
    assert "```" not in text, "a prompt containing a code fence needs different framing"
    return f"```{lang}\n{text.rstrip()}\n```"


def phase_1() -> str:
    from social_semiotics import review_prompts
    from social_semiotics import step_2_multimodal_analysis as s2
    from social_semiotics import step_3_video_analysis as s3
    from social_semiotics import step_4_social_semiotics as s4

    active = [
        (
            "step 2 — image / keyframe",
            "step_2_multimodal_analysis.py",
            s2.PROMPT,
            "Describes one still: people, setting, text in the image, depicted action.",
        ),
        (
            "step 3 — video",
            "step_3_video_analysis.py",
            s3.PROMPT,
            "Describes the clip: who appears, setting, spoken or written words, sequence of events.",
        ),
        (
            "step 4 — integrated analysis",
            "step_4_social_semiotics.py",
            s4.PROMPT,
            "Writes the human-readable social-semiotic description from text plus available media descriptions.",
        ),
    ]
    candidate = [
        ("common preamble", "review_prompts.py: COMMON", review_prompts.COMMON),
        ("image", "review_prompts.py: IMAGE", review_prompts.IMAGE),
        ("video", "review_prompts.py: VIDEO", review_prompts.VIDEO),
        ("synthesis", "review_prompts.py: SYNTHESIS", review_prompts.SYNTHESIS),
    ]

    lines = [
        "# Phase 1 system prompts",
        "",
        "Phase 1 is the social-semiotic description: what an item represents, who it shows, and how the item",
        "makes meaning — before any Laclauian reading. Three prompts produce it, and they are the active ones:",
        "the candidate wording in `review_prompts.py` is written but **not** in use, because the issue requires",
        "review before active prompts are replaced.",
        "",
        "Digests are SHA-256, first 12 hex characters. A stored analysis should be read against the digest of the",
        "prompt that produced it; `analysis/phase_1/tools/prompt_audit.py` prints the set digest for a run.",
        "",
        "## Active prompts",
        "",
        "| Step | File | Characters | Digest |",
        "| --- | --- | --- | --- |",
    ]
    for label, file, text, _ in active:
        lines.append(f"| {label} | `{file}` | {len(text)} | `{digest(text)}` |")

    lines += [
        "",
        "They share four properties, and each is a decision:",
        "",
        "- **Short.** The two media prompts are ~300 characters and the integrated one ~730: description",
        "  tasks, not theory essays.",
        "- **Observational.** Each ends with a prohibition on inferring political positions, ideology or",
        "  intentions. Phase 1 describes; phase 2 interprets.",
        "- **Mode-specific.** The image prompt says what a still cannot establish (nothing about sequences,",
        "  sound or the rest of a video); the video prompt asks for words *you can identify*.",
        "- **Evidence-first.** The item's text is appended after the prompt, labelled, and never rewritten.",
        "",
    ]

    for label, _file, text, purpose in active:
        lines += [f"## {label}", "", f"*{purpose}*", "", fence(text), ""]

    lines += [
        "## How a prompt reaches the model",
        "",
        "The prompt is the instruction; the evidence is appended as a second block by the step that owns it.",
        "For step 4 the block is assembled like this (`_sources_block`):",
        "",
        "```text",
        "SOURCE TEXT (<language>):",
        "<the item's title and text, whitespace-collapsed>",
        "",
        "TRANSCRIPT:",
        "<when a transcript exists>",
        "",
        "IMAGE DESCRIPTION:",
        "<the step-2 output, when there was an image>",
        "",
        "VIDEO DESCRIPTION:",
        "<the step-3 output, when there was a video>",
        "```",
        "",
        "The labels are not decoration: they are how the model keeps a generated description separate from the",
        "source's own words, and how a later reader can tell which claim rested on which evidence.",
        "",
        "## Candidate prompts, written but not active",
        "",
        "`review_prompts.py` holds the longer wording proposed in the issue: a common preamble plus",
        "chapter-mapped instructions for each step. It is exercised by tests and by the review harness, and it is",
        "**not** wired into the pipeline. Adopting it is a reviewed decision, not a refactor.",
        "",
        "| Candidate | Source | Characters | Digest |",
        "| --- | --- | --- | --- |",
    ]
    for label, file, text in candidate:
        lines.append(f"| {label} | `{file}` | {len(text)} | `{digest(text)}` |")

    lines += [""]
    for label, file, text in candidate:
        lines += [f"### Candidate — {label}", "", f"*`{file}`*", "", fence(text), ""]

    return "\n".join(lines).rstrip() + "\n"


def phase_2() -> str:
    v2 = (PACKAGE_2 / "system_prompt_v2.md").read_text(encoding="utf-8")
    v1 = (PACKAGE_2 / "system_prompt_v1.md").read_text(encoding="utf-8")
    lines = [
        "# Phase 2 system prompts",
        "",
        "Phase 2 is the Laclauian reading: articulation, nodal points, equivalence and difference, empty and",
        "floating signifiers, frontiers and antagonism, subject positions, naming, dislocation and hegemony. It",
        "reads phase 1's stored output and the source text; it never sees media.",
        "",
        "Two wordings exist. **v2 is the active evaluation candidate** (`step_1_discourse_analysis.py` reads",
        "`system_prompt_v2.md` at import and records its SHA-256 in every result). v1 is kept for",
        "reproducibility: results produced with it must remain readable as results of *that* wording.",
        "",
        "| Version | File | Lines | Characters | Digest (12) |",
        "| --- | --- | --- | --- | --- |",
        f"| v2 (active candidate) | `system_prompt_v2.md` | {len(v2.splitlines())} | {len(v2)} | `{digest(v2)}` |",
        f"| v1 (retained) | `system_prompt_v1.md` | {len(v1.splitlines())} | {len(v1)} | `{digest(v1)}` |",
        "",
        f"Full SHA-256 of the active prompt: `{full_digest(v2)}`",
        "",
        "## v2 — structure",
        "",
        "| Section | What it fixes |",
        "| --- | --- |",
        "| Role and objective | Laclau and Mouffe only; the same framework for every political item |",
        "| Theoretical authority and citation key | nine fixed references, each with chapters; secondary sources clarifying only |",
        "| Input and evidence | evidence never instructions; phase-1 descriptions are secondary observations |",
        "| Sections 1–12 | situation/demands, articulation, nodal points, difference/equivalence, empty/floating signifiers, frontiers, subject positions, naming/affect, dislocation/hegemony, plurality, synthesis, limitations |",
        "| Reporting rules | evidence spans, reference keys, no invented pages, no scores, no taxonomy |",
        "",
        "Each of the twelve sections carries its own evidential discipline. Section 5, for example, separates an",
        "empty signifier (a particular invested with a wider project) from a floating one (a signifier contested",
        "between articulations), and refuses the inference that a vague term is empty. Section 6 refuses to",
        "treat conflict, disagreement or non-mention as antagonism or exclusion.",
        "",
        "## v2 — verbatim",
        "",
        fence(v2, "markdown"),
        "",
        "## v1 — verbatim, retained for reproducibility",
        "",
        fence(v1, "markdown"),
        "",
        "## How the evidence reaches phase 2",
        "",
        "`_evidence(item)` joins the stored phase-1 record with the source text. The prompt is a system-level",
        "instruction; the item is data. Phase 2 results record `prompt_version`, `prompt_id`, `prompt_sha256` and",
        '`prompt_path` beside the analysis, which is what makes "which prompt produced this?" answerable without',
        "trusting a changelog.",
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"


def phase_3() -> str:
    lines = [
        "# Phase 3 system prompts",
        "",
        "**Phase 3 has no prompts, and no code.** `analysis/phase_3/extensions/` contains two design documents —",
        "`CANDIDATE_THEORY.md` and `CONTROVERSY_MAPPING.md` — and nothing that calls a model. This file records",
        "that absence deliberately, because a prompt document that quietly omitted phase 3 would read as an",
        "oversight rather than a decision.",
        "",
        "The issue's own rule: *\"Do not implement, refactor or expand them before phases 1 and 2 are robust. No",
        'plugin framework or experimental methods now."*',
        "",
        "## What phase 3 is for, and what it may not do",
        "",
        "| Candidate module | Theory | Role if it is ever built |",
        "| --- | --- | --- |",
        "| Luhmann | systems theory | a **comparative** reading reported beside a Laclauian one, never blended into it |",
        "| Lacanian layer | enjoyment / *jouissance* | an **affect** module: what attaches a subject to a discourse |",
        "| Controversy mapping | ANT-informed method | map a sociotechnical controversy; a method with an ontology, not a vocabulary |",
        "",
        "The reason for the separation is stated in `CANDIDATE_THEORY.md` and is worth repeating here: Laclau and",
        "Mouffe explain meaning as the articulation of demands; Luhmann explains it as the operation of",
        "communication systems. A record that mixed them could not be attributed to either, and an unattributable",
        "record is not a finding.",
        "",
        "## What a phase-3 prompt would have to satisfy before it is written",
        "",
        "- **Attribution.** Every claim names the theory that licenses it. No shared vocabulary across modules.",
        "- **Separate records.** A phase-3 module writes its own table, keyed to the same source id. It never",
        "  appends fields to a phase-2 record.",
        "- **No gate on phase 2.** Phase 2 must run unchanged whether or not a phase-3 module exists.",
        "- **Sources with pages.** The same standard as phase 2: fixed reference keys, chapter-level, no invented",
        "  page numbers, no claims of having read what was not supplied.",
        "- **A test that the module is optional.** Removing `analysis/phase_3` must leave phases 1 and 2 green.",
        "",
        "Until those hold, the honest state is the one in the repository: two documents and no prompt.",
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    wrote = {
        "PHASE_1_PROMPTS.md": phase_1(),
        "PHASE_2_PROMPTS.md": phase_2(),
        "PHASE_3_PROMPTS.md": phase_3(),
    }
    for name, text in wrote.items():
        (OUT / name).write_text(text, encoding="utf-8")
        print(f"{name}: {len(text)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
