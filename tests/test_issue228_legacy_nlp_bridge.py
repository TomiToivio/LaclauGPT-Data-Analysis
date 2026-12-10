"""#228: the bridge between legacy EP24 NLP outputs and the Phase 1 multimodality pipeline.

The three legacy outputs each needed a translation, and each translation has a failure mode that this file
pins:

* a topic label becoming a role assignment (it must not: only evidence assigns a role);
* an entity losing its category, so a place cannot be geocoded and a private person cannot be anonymised;
* a sentiment without a target being reported as a political evaluation.
"""

from __future__ import annotations

import re

import pytest
from multimodality.legacy_nlp_bridge import (
    CONTEXTED_TOPICS,
    ENTITY_POLICY,
    IGNORED_BUT_KNOWN,
    LEGACY_SENTIMENT_NOTE,
    UnknownCategoryError,
    anonymise,
    person_disposition,
    policy_for,
    render_stage0_entities,
    sentiment_problems,
    signifier_candidates,
)
from multimodality.stage1_nlp import TargetedSentiment
from multimodality.step_2_video_analysis import (
    FALLBACK_SYSTEM_PROMPT,
    build_user_prompt,
    load_system_prompt,
)


class _Topic:
    def __init__(self, label: str, topic_id: str, score: float) -> None:
        self.label, self.topic_id, self.score = label, topic_id, score


class _Mention:
    def __init__(self, surface: str, label: str) -> None:
        self.surface, self.native_label = surface, label


# ---- the taxonomy the owner specified -------------------------------------------------------------


def test_every_category_the_owner_named_has_a_policy() -> None:
    for label in (
        "PERSON",
        "ORG",
        "NORP",
        "FAC",
        "LOC",
        "GPE",
        "PRODUCT",
        "WORK_OF_ART",
        "EVENT",
        "LAW",
        "LANGUAGE",
        "DATE",
        "TIME",
    ):
        assert label in ENTITY_POLICY, f"{label} has no policy"


def test_the_noise_categories_are_known_and_ignored_rather_than_unknown() -> None:
    for label in ("PERCENT", "MONEY", "QUANTITY", "CARDINAL", "ORDINAL"):
        assert policy_for(label).treatment == "ignore"
    assert IGNORED_BUT_KNOWN == {"PERCENT", "MONEY", "QUANTITY", "CARDINAL", "ORDINAL"}


def test_an_unknown_category_fails_loudly() -> None:
    with pytest.raises(UnknownCategoryError):
        policy_for("SOMETHING_NEW")


def test_the_treatments_match_the_owner_s_instructions() -> None:
    assert policy_for("PERSON").treatment == "match_and_anonymise"
    assert policy_for("GPE").treatment == "geocode"
    assert policy_for("FAC").treatment == "geocode"
    assert policy_for("EVENT").treatment == "timeline"
    assert policy_for("DATE").treatment == "timeline"
    assert policy_for("PRODUCT").treatment == "catalogue"
    assert policy_for("LAW").treatment == "catalogue"
    assert policy_for("LANGUAGE").treatment == "language_gate"


# ---- persons ---------------------------------------------------------------------------------------


def test_a_public_role_person_keeps_their_name() -> None:
    result = person_disposition("Petrus Pennanen", ["Petrus Pennanen", "Sanna Marin"])
    assert (result.disposition, result.rendered) == ("public_role", "Petrus Pennanen")


def test_an_unmatched_person_becomes_grassroots_and_anonymous() -> None:
    result = person_disposition("Matti Meikäläinen", ["Petrus Pennanen"])
    assert result.disposition == "grassroots"
    assert result.rendered.startswith("anon:")
    assert "Meikäläinen" not in result.rendered


def test_an_ambiguous_match_is_unresolved_not_grassroots() -> None:
    result = person_disposition("Marin", ["Sanna Marin"], ambiguous=True)
    assert result.disposition == "unresolved_ambiguous"
    assert result.rendered.startswith("anon:")


def test_the_pseudonym_is_stable_and_case_insensitive() -> None:
    assert anonymise("Matti Meikäläinen") == anonymise("  matti meikäläinen ")
    assert anonymise("Matti") != anonymise("Maija")


def test_the_pseudonym_carries_no_name() -> None:
    assert "matti" not in anonymise("Matti").lower()


# ---- topics ----------------------------------------------------------------------------------------


def test_a_topic_label_never_becomes_a_role() -> None:
    candidates = signifier_candidates([_Topic("immigration", "t1", 0.82)])
    assert len(candidates) == 1
    assert candidates[0].role is None
    assert candidates[0].role_basis == "not_assigned_by_topic_detection"
    assert "unassigned" in candidates[0].as_prompt_line()


def test_the_contested_topics_are_context_not_a_closed_list() -> None:
    assert "immigration" in CONTEXTED_TOPICS
    # a topic outside the vocabulary is still a candidate
    assert len(signifier_candidates([_Topic("tax policy", "t9", 0.5)])) == 1


def test_a_blank_topic_label_is_skipped_rather_than_guessed() -> None:
    assert signifier_candidates([_Topic("  ", "t0", 0.9)]) == []


# ---- rendering the Stage 0 block -------------------------------------------------------------------


def test_the_block_names_the_persons_in_public_role_and_anonymises_the_rest() -> None:
    block = render_stage0_entities(
        [_Mention("Petrus Pennanen", "PERSON"), _Mention("Matti Meikäläinen", "PERSON")],
        approved_persons=["Petrus Pennanen"],
    )
    assert "Petrus Pennanen" in block
    assert "Matti Meikäläinen" not in block
    assert "anon:" in block


def test_the_block_groups_by_category_and_states_the_treatment() -> None:
    block = render_stage0_entities(
        [_Mention("Finland", "GPE"), _Mention("EU AI Act", "LAW"), _Mention("ChatGPT", "PRODUCT")]
    )
    assert "**GPE** (geocode)" in block
    assert "**LAW** (catalogue)" in block
    assert "**PRODUCT** (catalogue)" in block


def test_the_block_drops_noise_categories() -> None:
    block = render_stage0_entities([_Mention("42 %", "PERCENT"), _Mention("Finland", "GPE")])
    assert "PERCENT" not in block
    assert "Finland" in block


def test_an_unpoliced_category_is_reported_not_dropped() -> None:
    block = render_stage0_entities([_Mention("something", "NEW_LABEL")])
    assert "UNMAPPED" in block and "NEW_LABEL" in block


def test_an_empty_mention_list_renders_nothing() -> None:
    assert render_stage0_entities([]) == ""


def test_the_block_reaches_the_user_prompt() -> None:
    block = render_stage0_entities([_Mention("Finland", "GPE")])
    prompt = build_user_prompt(transcript="hello", stage0_entities=block)
    assert "Entities extracted upstream" in prompt
    assert "Finland" in prompt


# ---- sentiment -------------------------------------------------------------------------------------


def test_a_targeted_sentiment_needs_a_known_target_evidence_and_a_justification() -> None:
    good = TargetedSentiment(
        id="ts1",
        evidence_ids=["ev1"],
        target_id="entity:eu",
        polarity="negative",
        justification="the speaker attributes constraint to the EU as the actor imposing it",
    )
    assert sentiment_problems(good, known_target_ids=["entity:eu"]) == []

    bare = TargetedSentiment(
        id="ts2",
        evidence_ids=["ev1"],
        target_id="entity:unknown",
        polarity="negative",
        justification="bad",
    )
    problems = sentiment_problems(bare, known_target_ids=["entity:eu"])
    assert any("not an entity or signifier the pipeline knows" in problem for problem in problems)
    assert any("justification" in problem for problem in problems)


def test_an_unresolved_target_is_refused_rather_than_scored() -> None:
    sentiment = TargetedSentiment(
        id="ts3",
        evidence_ids=["ev1"],
        target_id="",
        polarity="neutral",
        justification="nothing much either way",
    )
    problems = sentiment_problems(sentiment, known_target_ids=["entity:eu"])
    assert any("without a target" in problem for problem in problems)


def test_the_legacy_sentiment_note_forbids_reading_it_as_political_evaluation() -> None:
    assert "must never be reported as a political evaluation" in LEGACY_SENTIMENT_NOTE


# ---- the prompt says all of this -------------------------------------------------------------------

PROMPT_CASES = {
    "topics are candidates": "candidate signifier",
    "no role assignment": "Do not label a topic an empty signifier",
    "person anonymisation": "anon:",
    "org scope": "advocacy organisations",
    "norp includes AI ideologies": "accelerationist",
    "geocoding": "go to a map",
    "data centres": "data centre",
    "product vendors": "ChatGPT",
    "source texts": "The Singularity Is Near",
    "event timeline rule": "enters a timeline only with a date",
    "law": "EU AI Act",
    "targeted sentiment": "A sentiment without a target is not an observation",
    "mixed and irony": "a quoted insult is not the speaker's evaluation",
}


def _flat(text: str) -> str:
    """Collapse the prompt's hard wrapping so a phrase is not lost to a line break."""
    return re.sub(r"\s+", " ", text)


@pytest.mark.parametrize("case,needle", PROMPT_CASES.items())
def test_the_step_2_prompt_explains_the_case(case: str, needle: str) -> None:
    prompt = _flat(load_system_prompt())
    assert _flat(needle) in prompt, f"the prompt does not cover {case}"


def test_the_embedded_copy_carries_the_same_instructions() -> None:
    assert "Do not label a topic an empty signifier" in FALLBACK_SYSTEM_PROMPT
    assert "TARGETED SENTIMENT" in FALLBACK_SYSTEM_PROMPT
