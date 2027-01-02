"""Phase 2 contract tests: one readable Laclauian step (#675).

The model is a recorder. These tests prove what phase 2 is asked, that it
reads phase 1's persisted description rather than importing phase 1, and that
a completed or failed step is resumable without silently repeating work.
"""

from __future__ import annotations

import pathlib
import sys
from hashlib import sha256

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
    assert "ALL political discourse" in prompt
    assert "Never use a binary populism classifier" in prompt
    assert "Only Laclau and Mouffe" in prompt
    assert "optional Phase 3" in prompt
    for reference in (
        "[HSS]",
        "[ES]",
        "[OPR]",
        "[EL]",
        "[SM]",
        "[TO]",
        "[ST]",
        "[AN]",
        "[HA]",
        "[MA]",
        "[GH]",
    ):
        assert reference in prompt
    assert "12. EVIDENCE LIMITATIONS AND ALTERNATIVE READINGS" in prompt


def test_the_handoff_is_the_phase1_description_and_source_text(tmp_path) -> None:
    model = Recorder()
    result = run_phase_2(item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=model)
    assert result.done
    prompt, evidence = model.calls[0]
    assert "PHASE 1 SOCIAL-SEMIOTIC ANALYSIS:" in evidence
    assert "SOURCE ID: s1" in evidence
    assert PHASE1 in evidence
    assert "SOURCE TEXT:" in evidence
    assert "MODES AVAILABLE IN PHASE 1: text" in evidence


def test_an_empty_model_reply_is_a_failure(tmp_path) -> None:
    result = run_phase_2(
        item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=Recorder(reply="")
    )
    assert result.status == "failed"
    assert "empty" in result.error


def test_a_failed_model_call_keeps_its_diagnostic_message(tmp_path) -> None:
    class TruncatingModel:
        def __call__(self, prompt: str, evidence: str) -> str:
            raise ValueError(
                "Model response truncated at max_tokens=16384 (finish_reason=length); "
                "raise LACLAUGPT_PHASE1_MAX_TOKENS (or LACLAUGPT_MAX_TOKENS) or use a non-thinking model."
            )

    result = run_phase_2(
        item(), DiscourseStore(tmp_path / "phase2.sqlite3"), analyze=TruncatingModel()
    )
    assert result.status == "failed"
    assert result.error.startswith("ValueError: ")
    assert "truncated at max_tokens=16384" in result.error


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
    assert set(result.output) == {
        "analysis",
        "prompt_version",
        "evidence_modes",
        "prompt_id",
        "prompt_path",
        "prompt_sha256",
    }
    assert result.output["prompt_version"] == "phase2-discourse-draft-v2"
    assert (
        result.output["prompt_sha256"]
        == sha256(step_1_discourse_analysis.PROMPT.encode("utf-8")).hexdigest()
    )


def test_universal_lens_attribution_and_theory_boundary() -> None:
    docstring = step_1_discourse_analysis.__doc__ or ""
    prompt = step_1_discourse_analysis.PROMPT
    assert "Toivio" in docstring and "Palonen" in docstring
    assert "Palonen" not in prompt
    analytical = prompt.split("ANALYTICAL PROCEDURE AND REQUIRED REPORT", 1)[1]
    for forbidden in ("jouissance", "Lacanian", "Luhmann", "Žižek", "fantasmatic"):
        assert forbidden not in analytical
    assert "Concepts developed by Laclau and Mouffe themselves" in prompt
