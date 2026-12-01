"""The prompt audit must catch drift, not merely pass (#675).

A checker that always returns "fine" is worse than none: it is a claim of review that nobody performed.
These tests therefore exercise the checker against deliberately broken prompt text as well as the real
files — a dropped concept and a phase-2 term introduced into a phase-1 prompt both have to fail.

The audit is also the place where prompt identity is recorded. `set_digest` changes when any audited
prompt changes, which is the evidence the issue asks for when it says results must not be passed off as
the output of a methodology they predate.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "prompt_audit", REPO / "analysis" / "phase_1" / "tools" / "prompt_audit.py"
)
assert SPEC and SPEC.loader
audit_tool = importlib.util.module_from_spec(SPEC)
sys.modules["prompt_audit"] = audit_tool
SPEC.loader.exec_module(audit_tool)


class TestTheShippedState:
    def test_the_proposal_covers_most_of_the_required_concepts(self):
        """15/20 is the measured state at the time of writing; the gaps are named, not hidden."""
        report = audit_tool.audit()
        present = [row for row in report["proposed_coverage"] if row["present"]]

        assert len(present) >= 15, [
            row["concept"] for row in report["proposed_coverage"] if not row["present"]
        ]

    def test_the_active_prompts_keep_the_phase_two_boundary(self):
        report = audit_tool.audit()

        assert report["phase_two_terms_in_active"] == []
        assert report["classification_instructions_in_active"] == []

    def test_the_active_prompts_are_named_by_digest(self):
        report = audit_tool.audit()
        active = [row for row in report["prompts"] if row["kind"] == "active"]

        assert len(active) == 3
        assert all(len(row["digest"]) == 12 for row in active)
        assert len(report["set_digest"]) == 12

    def test_the_audit_runs_as_a_command_and_reports_the_findings(self, capsys):
        assert audit_tool.main([]) == 0
        printed = capsys.readouterr().out

        assert "prompt set digest" in printed
        assert "required concepts" in printed


class TestItCatchesDrift:
    def test_a_dropped_concept_is_reported(self):
        prompts = [
            audit_tool.PromptUnderAudit(
                "synthetic",
                "Describe the genre and the social frame.",
                "proposed",
            )
        ]

        concepts, _leaks = audit_tool.coverage(prompts)
        missing = [label for label, _source, present in concepts if not present]

        assert "collective identity" in missing
        assert "naming / evaluation" in missing

    def test_a_phase_two_term_in_a_proposed_prompt_is_visible(self):
        prompts = [
            audit_tool.PromptUnderAudit(
                "synthetic",
                "Describe the item and identify its nodal points and any chain of equivalence.",
                "proposed",
            )
        ]

        _concepts, leaks = audit_tool.coverage(prompts)

        assert [label for label, _pattern, present in leaks if present] == [
            "nodal point",
            "chain of equivalence",
        ]

    def test_a_negated_instruction_is_not_a_violation(self):
        """ "Do not classify ideology" states the boundary; it does not cross it."""
        text = "Do not classify ideology, populism or discourse formations, and do not speculate."

        assert audit_tool.affirmative(r"classify (the )?ideolog", text) is False

    def test_an_affirmative_instruction_is_a_violation(self):
        text = "Classify the ideology of the speaker and assign a populism score."

        assert audit_tool.affirmative(r"classify (the )?ideolog", text) is True
        assert audit_tool.affirmative(r"populism score", text) is True

    def test_the_digest_changes_when_the_wording_changes(self):
        first = audit_tool.PromptUnderAudit("p", "Describe the items.", "active")
        second = audit_tool.PromptUnderAudit("p", "Describe the items carefully.", "active")

        assert first.digest != second.digest


class TestProposalParsing:
    def test_the_methodology_file_yields_three_proposed_prompts(self):
        proposed = audit_tool.proposed_prompts()

        assert [prompt.name for prompt in proposed] == ["step_2", "step_3", "step_4"]
        assert all(prompt.kind == "proposed" for prompt in proposed)
        assert all(len(prompt.text) > 200 for prompt in proposed)

    def test_the_proposals_are_marked_as_proposals(self):
        """Nothing may quietly promote the proposed wording into the active prompts."""
        active = audit_tool.active_prompts()
        proposed = audit_tool.proposed_prompts()

        assert {prompt.digest for prompt in active}.isdisjoint(
            {prompt.digest for prompt in proposed}
        )
