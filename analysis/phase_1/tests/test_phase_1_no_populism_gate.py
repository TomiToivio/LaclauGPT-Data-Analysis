"""The same analytical frame must be applied to every item (#675).

The issue makes this a methodological condition, not a preference: theories of populism are general
instruments for political meaning-making, and no item may be routed to a different prompt because of a
presumed ideology. A routing gate is easy to add later by accident — one `if "populism" in text:` and the
corpus is silently split into two methods — so the invariant is pinned here rather than only described in
METHODOLOGY.md.

Three items are run: a conventionally populist one (people against a corrupt elite), an explicitly
anti-populist one (populism as a threat to democracy), and a technocratic one (a ministry's tax proposal).
If phase 1 ever learned to treat them differently, the prompts leaving the pipeline would differ. They must
not.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from social_semiotics import Phase1Store, SourceItem, run_phase_1  # noqa: E402
from social_semiotics import step_2_multimodal_analysis, step_3_video_analysis  # noqa: E402
from social_semiotics import step_4_social_semiotics  # noqa: E402

ANALYSIS = (
    "The item frames a political dispute in the terms its speaker chose.\n\n"
    "Actors and groups: the speaker names a collective 'we' and an opposing institution.\n\n"
    "Claims: the text asserts a wrong to be corrected, without stating a policy instrument."
)

ITEMS = {
    "conventionally populist": "The people have been robbed by a corrupt elite that despises them.",
    "explicitly anti-populist": "Populism threatens parliamentary democracy and must be resisted.",
    "technocratic": "The ministry proposes a tax reform to be evaluated by an independent panel.",
}


class CapturingModel:
    """Records every prompt it is given, and answers with the same analysis for all of them."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def __call__(self, prompt: str, media: str) -> str:
        self.prompts.append(prompt)
        return ANALYSIS


def run(item_text: str, tmp_path: Path) -> CapturingModel:
    model = CapturingModel()
    run_phase_1(
        SourceItem(source_id=f"urn:{abs(hash(item_text))}", project_id="ai26", text=item_text),
        Phase1Store(tmp_path / "p1.sqlite3"),
        analyze=model,
    )
    return model


def test_the_analysis_prompt_is_identical_for_populist_anti_populist_and_technocratic_items(
    tmp_path,
):
    prompts = {
        label: run(text, tmp_path / label.replace(" ", "-")) for label, text in ITEMS.items()
    }

    first_prompts = {label: model.prompts[0] for label, model in prompts.items()}

    assert len(set(first_prompts.values())) == 1, (
        "the same analytical frame must reach every item; these prompts differ:\n"
        + "\n".join(f"{label}: {prompt[:80]}…" for label, prompt in first_prompts.items())
    )
    assert first_prompts["conventionally populist"] == step_4_social_semiotics.PROMPT


def test_every_item_receives_the_same_number_of_model_calls(tmp_path):
    """A gate would also change *which* steps run: a text-only item must not gain a media call."""
    calls = {
        label: len(run(text, tmp_path / label.replace(" ", "-")).prompts)
        for label, text in ITEMS.items()
    }

    assert set(calls.values()) == {1}, (
        f"text-only items all run exactly one model step, got {calls}"
    )


def test_no_prompt_asks_for_a_populism_or_ideology_label():
    """Saying 'do not classify' is required; asking for a label is forbidden."""
    for name, prompt in {
        "step_2_multimodal_analysis": step_2_multimodal_analysis.PROMPT,
        "step_3_video_analysis": step_3_video_analysis.PROMPT,
        "step_4_social_semiotics": step_4_social_semiotics.PROMPT,
    }.items():
        for sentence in prompt.replace("\n", " ").split(". "):
            lowered = sentence.lower()
            if "populism" in lowered or "ideolog" in lowered:
                assert "do not" in lowered or "without" in lowered, (
                    f"{name} mentions populism/ideology in a sentence that does not forbid a label: "
                    f"{sentence!r}"
                )


def test_no_step_prompt_offers_a_scoring_schema():
    for prompt in (
        step_2_multimodal_analysis.PROMPT,
        step_3_video_analysis.PROMPT,
        step_4_social_semiotics.PROMPT,
    ):
        lowered = prompt.lower()
        for forbidden in ("score", "0-1", "0–1", "label:", "classify the"):
            assert forbidden not in lowered, (
                f"{forbidden!r} suggests the model should produce a label"
            )


def test_the_stored_result_has_no_ideology_field():
    """The record is what later phases read; a label smuggled into it is a gate that already ran."""
    from social_semiotics.models import Phase1Result

    keys = set(Phase1Result.model_fields)
    forbidden = {"ideology", "populism", "label", "score", "classification", "is_populist"}

    assert not (keys & forbidden), f"unexpected analytical fields on the record: {keys & forbidden}"
