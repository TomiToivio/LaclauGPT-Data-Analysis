"""The owner's five decisions of 2026-12-10 (#866), as tests that would fail if the code drifted.

Each test names the decision it holds. A decision that exists only in a chat message is a decision the next
agent will re-open.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.ep24_compat.contract import Mention, TopicSignal
from laclaugpt_data_analysis.ep24_compat.decisions import (
    APPROVED_ROSTERS,
    CONFLICT_EXPECTATIONS,
    KNOWN_PARTY_CONFLICTS,
    LEGACY_WORKBOOK,
    SIGNIFIER_ROLE_POLICY,
    THEME_VOCABULARY,
    VOCABULARY,
    SignifierRole,
    check_vocabulary,
    resolve_party_conflict,
    roster_or_refuse,
    theme_id,
)

BASE_MENTION = {
    "surface": "Sanna Marin",
    "span": {"start": 0, "end": 11},
    "type_id": "person",
    "type_source": "spacy_label",
    "privacy_class": "public_figure",
    "identity_basis": "approved_roster",
    "canonical_id": "person:sanna_marin",
    "display_name": "Sanna Marin",
    "resolution": "resolved",
}


# ---------------------------------------------------------------- 1. the roster


def test_the_legacy_workbook_is_an_approved_roster() -> None:
    assert "legacy_workbook" in APPROVED_ROSTERS
    assert APPROVED_ROSTERS["legacy_workbook"] is LEGACY_WORKBOOK


def test_an_identity_from_the_workbook_is_accepted_and_names_its_roster() -> None:
    mention = Mention(**BASE_MENTION, roster_id="legacy_workbook")
    assert mention.roster_id == "legacy_workbook"


def test_an_identity_from_an_unapproved_roster_is_refused() -> None:
    with pytest.raises(ValueError, match="not approved"):
        Mention(**BASE_MENTION, roster_id="someone_elses_spreadsheet")


def test_an_approved_roster_identity_must_name_the_roster() -> None:
    with pytest.raises(ValueError, match="must name its roster"):
        Mention(**BASE_MENTION)


def test_a_corroborated_public_role_carries_no_roster_id() -> None:
    with pytest.raises(ValueError, match="only an approved-roster identity"):
        Mention(
            **{**BASE_MENTION, "identity_basis": "corroborated_public_role"},
            roster_id="legacy_workbook",
        )


def test_the_roster_lookup_is_explicit() -> None:
    assert roster_or_refuse("legacy_workbook").roster_id == "legacy_workbook"
    with pytest.raises(ValueError):
        roster_or_refuse("made_up")


# ---------------------------------------------------------------- 2. party conflicts


def test_country_separates_parties_that_share_a_name() -> None:
    resolution = resolve_party_conflict(
        [
            {"name": "Democrats", "country": "US", "ep_group": ""},
            {"name": "Democrats", "country": "IT", "ep_group": "S&D"},
        ],
        country="IT",
    )
    assert resolution.resolved and resolution.chosen is not None
    assert resolution.chosen["country"] == "IT"
    assert "country" in resolution.used


def test_the_ep_group_separates_two_parties_in_one_country() -> None:
    resolution = resolve_party_conflict(
        [
            {"name": "Party A", "country": "FR", "ep_group": "S&D"},
            {"name": "Party B", "country": "FR", "ep_group": "EPP"},
        ],
        country="FR",
        ep_group="EPP",
    )
    assert resolution.resolved and resolution.chosen is not None
    assert resolution.chosen["name"] == "Party B"


def test_a_conflict_neither_dimension_separates_stays_unresolved() -> None:
    resolution = resolve_party_conflict(
        [
            {"name": "Parti Socialiste", "country": "FR", "ep_group": "S&D"},
            {"name": "Place Publique", "country": "FR", "ep_group": "S&D"},
        ],
        country="FR",
        ep_group="S&D",
    )
    assert not resolution.resolved, (
        "choosing here would move every mention of one party under the other"
    )
    assert "not resolvable" in resolution.reason


@pytest.mark.parametrize("case", KNOWN_PARTY_CONFLICTS, ids=lambda c: str(c["case"]))
def test_the_three_named_conflicts_behave_as_recorded(case: dict) -> None:
    resolution = resolve_party_conflict(
        list(case["candidates"]), country=str(case["country"]), ep_group=str(case["ep_group"])
    )
    assert not resolution.resolved, CONFLICT_EXPECTATIONS[str(case["case"])]


def test_every_named_conflict_has_a_stated_expectation() -> None:
    for case in KNOWN_PARTY_CONFLICTS:
        assert str(case["case"]) in CONFLICT_EXPECTATIONS


# ---------------------------------------------------------------- 3. signifier roles


def test_a_codebook_role_is_accepted() -> None:
    role = SignifierRole(
        role="empty", source="codebook_entry", basis="codebook ai26.v3 entry freedom"
    )
    assert role.role == "empty"


def test_a_model_may_not_assign_a_role() -> None:
    with pytest.raises(ValueError, match="not a permitted source"):
        SignifierRole(role="floating", source="llm", basis="the model said so")


def test_a_role_needs_a_basis() -> None:
    with pytest.raises(ValueError, match="state its basis"):
        SignifierRole(role="nodal", source="manual_reviewer", basis="  ")


def test_the_policy_says_the_roles_are_predetermined_in_the_codebooks() -> None:
    assert "predetermined in the codebooks" in SIGNIFIER_ROLE_POLICY
    assert "No model assigns a role" in SIGNIFIER_ROLE_POLICY


# ---------------------------------------------------------------- 4. vocabulary


def test_the_three_vocabularies_are_distinct_terms_with_distinct_sources() -> None:
    assert set(VOCABULARY) == {"affect", "sentiment", "emotion"}
    assert "Laclau" in VOCABULARY["affect"].source
    assert "sentiment analysis" in VOCABULARY["sentiment"].source
    assert "social semiotics" in VOCABULARY["emotion"].source


def test_a_field_may_not_be_labelled_with_another_vocabulary() -> None:
    check_vocabulary("affect", "affect")
    with pytest.raises(ValueError, match="may only carry"):
        check_vocabulary("affect", "sentiment")
    with pytest.raises(ValueError, match="may only carry"):
        check_vocabulary("sentiment", "emotion")


def test_an_unknown_vocabulary_field_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown vocabulary field"):
        check_vocabulary("mood", "mood")


# ---------------------------------------------------------------- 5. themes


def test_the_paper_themes_are_the_vocabulary_for_now() -> None:
    assert THEME_VOCABULARY["labels"] == 122
    assert THEME_VOCABULARY["paper_reports"] == 127
    assert "open discrepancy" in str(THEME_VOCABULARY["discrepancy"])
    assert "paper's themes for the time being" in str(THEME_VOCABULARY["owner_decision"])


def test_a_theme_id_is_namespaced_to_the_paper() -> None:
    assert theme_id("Immigration") == "paper.theme.immigration"
    assert theme_id("  Climate   change ") == "paper.theme.climate_change"
    with pytest.raises(ValueError):
        theme_id("   ")


def test_a_topic_may_carry_a_paper_theme_and_nothing_else() -> None:
    topic = TopicSignal(signifier_id="freedom", status="not_matched", theme_id=theme_id("Freedom"))
    assert topic.theme_id == "paper.theme.freedom"
    with pytest.raises(ValueError, match="paper's theme vocabulary"):
        TopicSignal(signifier_id="freedom", theme_id="invented_theme")


# ---------------------------------------------------------------- the decisions stay review-only


def test_the_module_is_still_not_wired_into_a_live_runner() -> None:
    from laclaugpt_data_analysis.ep24_compat import decisions

    assert "review-only" in (decisions.__doc__ or "").lower()
