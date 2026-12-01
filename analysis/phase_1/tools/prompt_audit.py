"""Audit the phase-1 prompts against the approved methodology (#675).

The issue does two things at once: it fixes the theory (three named books, with chapters), and it
requires that the *proposed* prompt wording be reviewed before it replaces the active prompts. Both are
easy to lose in a later edit — a prompt gets reworded, a required concept quietly disappears, and the
only record of the old behaviour is a model output nobody can date.

So this tool does three things, and nothing else:

1. **Names each prompt by digest.** Every prompt's SHA-256 is printed, and a combined set digest. A stored
   analysis can then be tied to the wording that produced it — which is what "document model/prompt
   version" means in practice, and what stops an old result being passed off as the approved methodology.
2. **Checks the proposed prompts still cover the concepts the issue requires** — Kress's social frame and
   transduction, van Leeuwen's recontextualisation and cohesion, Moreno Barreneche's naming, enunciation,
   boundaries, narrative roles and leader self-presentation.
3. **Checks that no active prompt has crossed the phase boundary**: no Laclauian vocabulary, and no
   instruction to classify ideology or populism. Those belong to phase 2, which reads this output.

Read-only. ``--check`` exits non-zero on a violation, so CI can hold the line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    # Running this file directly puts the tool's own directory on sys.path, not the repository.
    sys.path.insert(0, str(REPO_ROOT))

PACKAGE = Path(__file__).resolve().parents[1] / "social_semiotics"
METHODOLOGY = PACKAGE / "METHODOLOGY.md"

#: Concepts the issue requires, as (label, pattern, source). A concept is "present" when its pattern
#: matches the prompt text case-insensitively. Patterns are deliberately loose: this checks that a
#: concept was not dropped, not that it was phrased exactly as in the book.
REQUIRED_CONCEPTS: tuple[tuple[str, str, str], ...] = (
    ("social frame", r"social(ly)? (frame|situat)", "Kress"),
    ("design", r"\bdesign\b", "Kress"),
    ("transformation / transduction", r"transduc|transformation", "Kress"),
    ("intermodal relations", r"intermodal|modes? .*reinforc|elaborat|extend", "Kress"),
    ("mode affordances", r"affordanc|what (each|a) mode makes available", "Kress"),
    ("representational function", r"represent", "van Leeuwen"),
    (
        "interpersonal positioning",
        r"interpersonal|position(s|ing)? (participants|viewers|speaker)",
        "van Leeuwen",
    ),
    ("textual / compositional", r"composition|textual function|information linking", "van Leeuwen"),
    ("recontextualisation", r"recontextualis", "van Leeuwen"),
    ("genre", r"\bgenre\b", "van Leeuwen"),
    ("style", r"\bstyle\b", "van Leeuwen"),
    ("modality", r"\bmodality\b|claimed credibility", "van Leeuwen"),
    ("rhythm / tempo", r"rhythm|tempo", "van Leeuwen"),
    ("collective identity", r"collective identit|identit(y|ies) .*construct", "Moreno Barreneche"),
    ("enunciation", r"enunciation|speaker/addressee|I/we/you/they", "Moreno Barreneche"),
    ("naming / evaluation", r"naming|evaluat|axiolog|figurativ", "Moreno Barreneche"),
    ("boundaries", r"boundar|inclusion/exclusion", "Moreno Barreneche"),
    ("narrative roles", r"narrative roles?|goals?,? (and )?obstacles", "Moreno Barreneche"),
    ("leader self-presentation", r"leader", "Moreno Barreneche"),
    ("performance", r"performance", "Moreno Barreneche"),
)

#: Vocabulary that belongs to phase 2. If it appears in a phase-1 prompt, the boundary has moved.
PHASE_TWO_TERMS: tuple[tuple[str, str], ...] = (
    ("nodal point", r"nodal point"),
    ("chain of equivalence", r"chain[s]? of equivalence|equivalential"),
    ("antagonism", r"antagonis"),
    ("hegemony", r"hegemon"),
    ("political frontier", r"political frontier|\bfrontier\b"),
    ("floating signifier", r"floating signifier|empty signifier"),
)

#: Instructions that would make phase 1 a classifier rather than a description.
CLASSIFIER_INSTRUCTIONS: tuple[tuple[str, str], ...] = (
    ("ideology label", r"classify (the )?ideolog|assign (an )?ideolog|ideology label"),
    ("populism label", r"classify .*populis|populism score|is this populist|populist/non-populist"),
    ("ideology gate", r"if (this|the item) is populist|only (analyse|analyze) populist"),
)


#: Words that turn an instruction into a prohibition. "Do not classify ideology" is the boundary being
#: stated, not crossed, and a checker that cannot tell those apart produces an alarm nobody trusts.
NEGATIONS = ("not ", "never ", "without ", "avoid ", "no ", "don't ", "cannot ")


def affirmative(pattern: str, text: str, *, window: int = 90) -> bool:
    """True when ``pattern`` appears somewhere that is not negated."""
    for match in re.finditer(pattern, text, re.IGNORECASE):
        before = text[max(0, match.start() - window) : match.start()].lower()
        if not any(negation in before for negation in NEGATIONS):
            return True
    return False


@dataclass(frozen=True)
class PromptUnderAudit:
    name: str
    text: str
    kind: str  # "active" or "proposed"

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()[:12]


def active_prompts() -> list[PromptUnderAudit]:
    """The prompts the package actually sends, imported rather than parsed out of the source."""
    from analysis.phase_1.social_semiotics import (
        step_2_multimodal_analysis,
        step_3_video_analysis,
        step_4_social_semiotics,
    )

    return [
        PromptUnderAudit("step_2_image", step_2_multimodal_analysis.PROMPT, "active"),
        PromptUnderAudit("step_3_video", step_3_video_analysis.PROMPT, "active"),
        PromptUnderAudit("step_4_analysis", step_4_social_semiotics.PROMPT, "active"),
    ]


def proposed_prompts(methodology: Path = METHODOLOGY) -> list[PromptUnderAudit]:
    """The quoted proposals in METHODOLOGY.md, in the order the file states them.

    The file writes each proposal as a blockquote under a bold heading, so the headings give the name and
    the ``>`` lines give the text. Parsing our own documentation is the point: if the proposal is edited,
    the audit sees the edit.
    """
    text = methodology.read_text(encoding="utf-8")
    blocks: list[PromptUnderAudit] = []
    name = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("**Step ") and "—" in stripped:
            name = stripped.strip("*").split("—")[0].strip().replace(" ", "_").lower()
        elif stripped.startswith("> ") and name:
            body = [stripped[2:]]
            blocks.append(PromptUnderAudit(name, "\n".join(body), "proposed"))
    # Consecutive blockquote lines belong to one prompt: merge by name, preserving order.
    merged: dict[str, list[str]] = {}
    order: list[str] = []
    for block in blocks:
        if block.name not in merged:
            merged[block.name] = []
            order.append(block.name)
        merged[block.name].append(block.text)
    return [PromptUnderAudit(key, "\n".join(merged[key]), "proposed") for key in order]


def coverage(
    prompts: list[PromptUnderAudit],
) -> tuple[list[tuple[str, str, bool]], list[tuple[str, str, bool]]]:
    """Which required concepts are present, and which phase-2 terms leaked in."""
    joined = "\n\n".join(prompt.text for prompt in prompts).lower()
    concepts = [
        (label, source, re.search(pattern, joined, re.IGNORECASE) is not None)
        for label, pattern, source in REQUIRED_CONCEPTS
    ]
    leaks = [
        (label, pattern, re.search(pattern, joined, re.IGNORECASE) is not None)
        for label, pattern in PHASE_TWO_TERMS
    ]
    return concepts, leaks


def audit() -> dict[str, object]:
    active = active_prompts()
    proposed = proposed_prompts()

    proposed_concepts, proposed_leaks = coverage(proposed)
    active_concepts, active_leaks = coverage(active)

    active_classifiers = [
        (label, affirmative(pattern, prompt.text))
        for prompt in active
        for label, pattern in CLASSIFIER_INSTRUCTIONS
    ]

    missing = [label for label, _source, present in proposed_concepts if not present]
    phase_two_in_active = [label for label, _pattern, present in active_leaks if present]
    active_classifies = [label for label, present in active_classifiers if present]

    # Two kinds of finding, kept apart on purpose. A **violation** is a prompt that has crossed a boundary
    # that must never move, and it fails CI. A **gap** is a concept the proposal does not yet cover — a
    # review finding for Tomi, since the issue requires his approval of the wording before it is adopted.
    problems: list[str] = []
    if phase_two_in_active:
        problems.append(
            f"active prompts contain phase-2 vocabulary: {', '.join(phase_two_in_active)}"
        )
    if active_classifies:
        problems.append(f"active prompts ask for classification: {', '.join(active_classifies)}")

    return {
        "prompts": [
            {
                "name": prompt.name,
                "kind": prompt.kind,
                "digest": prompt.digest,
                "chars": len(prompt.text),
            }
            for prompt in (*active, *proposed)
        ],
        "set_digest": hashlib.sha256(
            "".join(sorted(prompt.digest for prompt in (*active, *proposed))).encode("utf-8")
        ).hexdigest()[:12],
        "proposed_coverage": [
            {"concept": label, "source": source, "present": present}
            for label, source, present in proposed_concepts
        ],
        "active_coverage": [
            {"concept": label, "source": source, "present": present}
            for label, source, present in active_concepts
        ],
        "concept_gaps": missing,
        "phase_two_terms_in_active": phase_two_in_active,
        "classification_instructions_in_active": active_classifies,
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:  # noqa: C901 - one linear report, no branching worth extracting
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument(
        "--check", action="store_true", help="exit non-zero when a prompt crosses a phase boundary"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="also fail when the proposal does not cover a required concept (a review finding, not a violation)",
    )
    args = parser.parse_args(argv)

    report = audit()
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"prompt set digest: {report['set_digest']}")
        for prompt in report["prompts"]:
            print(
                f"  {prompt['kind']:8s} {prompt['name']:24s} {prompt['digest']}  {prompt['chars']:>5d} chars"
            )
        covered = sum(1 for row in report["proposed_coverage"] if row["present"])
        total = len(report["proposed_coverage"])
        print(f"\nproposed prompts cover {covered}/{total} required concepts")
        for row in report["proposed_coverage"]:
            if not row["present"]:
                print(f"  MISSING  {row['concept']} ({row['source']})")
        active_covered = sum(1 for row in report["active_coverage"] if row["present"])
        print(
            f"active prompts cover {active_covered}/{total} required concepts (they predate the proposal)"
        )
        for gap in report["concept_gaps"]:
            print(f"GAP     the proposal does not name this concept yet: {gap}", file=sys.stderr)
        for problem in report["problems"]:
            print(f"PROBLEM {problem}", file=sys.stderr)

    if args.check and report["problems"]:
        return 1
    if args.strict and report["concept_gaps"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
