"""Phase 2 contract tests: one readable Laclauian step (#675).

The model is a recorder. These tests prove what phase 2 is asked, that it
reads phase 1's persisted description rather than importing phase 1, and that
a completed or failed step is resumable without silently repeating work.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from discourse_analysis import (  # noqa: E402
    DiscourseStore,
    Phase1Handoff,
    run_phase_2,
    step_1_discourse_analysis,
)

PHASE1 = (
    "The item reports a government bill on artificial intelligence and an opposition objection. "
    "Actors: the government, the opposition and civil-society organisations. "
    "The contrast between government and opposition organises the item; no audience data is available."
)
TEXT = "Hallitus esittää tekoälyä koskevaa lakia. Oppositio vaatii riippumatonta valvontaa."


class Recorder:
    def __init__(self, reply: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.reply = reply

    def __call__(self, prompt: str, evidence: str) -> str:
        self.calls.append((prompt, evidence))
        if self.reply is not None:
            return self.reply
        return (
            "The item articulates a demand for independent oversight with an institutional subject. "
            "The government and opposition are positioned as competing subject positions; the frontier "
            "is procedural rather than a people/elite antagonism. No empty signifier is evidenced. "
            "Limitations: the source does not report the debate outcome or audience reception."
        )


def item(project: str = "ai26", source: str = "s1") -> Phase1Handoff:
    return Phase1Handoff(
        source_id=source,
        project_id=project,
        social_semiotics=PHASE1,
        text=TEXT,
        modes_available=["text"],
    )


def test_the_prompt_applies_laclau_to_all_political_material() -> None:
    prompt = step_1_discourse_analysis.PROMPT
    assert "Laclau" in prompt
    assert "Mouffe" in prompt
    assert "all political material" in prompt
    assert "regardless of whether" in prompt
    assert "Do not turn the analysis into a populism score" in prompt


def test_the_universal_lens_is_attributed_in_the_docstring_not_the_prompt() -> None:
    """The prompt carries one theory; who holds the position is documentation.

    The earlier prompt cited Emilia Palonen's formula as "an analytical vocabulary". That is
    an attribution, not a method step, and in a prompt it reads as a second theory to apply.
    The position stays, and stays attributed — in the docstring, where a reader looks for it.
    """
    docstring = step_1_discourse_analysis.__doc__ or ""
    assert "Toivio" in docstring and "Palonen" in docstring
    assert "Palonen" not in step_1_discourse_analysis.PROMPT


def _analytical_questions() -> str:
    """Only the bullets that ask the model to look at something."""
    return "\n".join(
        line for line in step_1_discourse_analysis.PROMPT.splitlines() if line.startswith("- ")
    ).lower()


def test_the_analytical_questions_use_only_laclau_and_mouffe() -> None:
    """A rival theory may be named to forbid it, never to ask for it.

    This is the guard for the theory boundary in METHODOLOGY.md: phase 2 is Laclau and Mouffe,
    and the Lacanian, systems-theoretical and rival discourse-analytic apparatus is phase 3.
    """
    questions = _analytical_questions()
    assert questions, "the prompt must ask something"
    for forbidden in (
        "lacan",
        "zizek",
        "jouissance",
        "luhmann",
        "fantasmatic",
        "fairclough",
        "affect",
        "psycholog",
        "palonen",
        "systems-theoretical",
    ):
        assert forbidden not in questions, f"{forbidden!r} is asked for in a phase-2 question"


def test_the_prompt_states_the_theory_boundary_and_its_vocabulary() -> None:
    prompt = step_1_discourse_analysis.PROMPT
    assert "only that theory" in prompt
    assert "phase 3" in prompt
    assert "Do not use Lacanian" in prompt
    for term in (
        "nodal point",
        "floating signifier",
        "empty signifier",
        "chain of equivalence",
        "logic of difference",
        "internal frontier",
        "antagonism",
        "hegemony",
        "subject position",
    ):
        assert term in prompt, f"{term!r} missing from the approved vocabulary"


def test_the_handoff_is_the_phase1_description_and_source_text(tmp_path) -> None:
    model = Recorder()
    result = run_phase_2(item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=model)
    assert result.done
    prompt, evidence = model.calls[0]
    assert "PHASE 1 SOCIAL-SEMIOTIC ANALYSIS:" in evidence
    assert PHASE1 in evidence
    assert "SOURCE TEXT:" in evidence
    assert "MODES AVAILABLE IN PHASE 1: text" in evidence


def test_an_empty_model_reply_is_a_failure(tmp_path) -> None:
    result = run_phase_2(
        item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=Recorder(reply="")
    )
    assert result.status == "failed"
    assert "empty" in result.error


def test_a_phase1_result_without_an_analysis_is_skipped(tmp_path) -> None:
    handoff = Phase1Handoff(source_id="s1", project_id="ai26", text="source only")
    result = run_phase_2(handoff, DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=Recorder())
    assert result.status == "skipped"
    assert result.reason == "no_phase1_analysis"


def test_a_thin_reply_is_a_failure(tmp_path) -> None:
    result = run_phase_2(
        item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=Recorder(reply="Too short.")
    )
    assert result.status == "failed"
    assert "at least 120" in result.error


def test_a_completed_source_is_not_sent_to_the_model_again(tmp_path) -> None:
    store = DiscourseStore(tmp_path / "phase2.sqlite3")
    first = Recorder()
    assert run_phase_2(item(), store, analyze=first).done

    second = Recorder()
    resumed = run_phase_2(item(), store, analyze=second)
    assert resumed.status == "skipped"
    assert resumed.reason == "already_completed"
    assert second.calls == []


def test_project_isolation_uses_the_same_source_id_without_collision(tmp_path) -> None:
    store = DiscourseStore(tmp_path / "phase2.sqlite3")
    assert run_phase_2(item("ai26"), store, analyze=Recorder()).done
    assert run_phase_2(item("ep24"), store, analyze=Recorder()).done


def test_the_record_has_no_phase3_extension_fields(tmp_path) -> None:
    result = run_phase_2(item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=Recorder())
    assert set(result.output) == {"analysis", "prompt_version", "evidence_modes"}
