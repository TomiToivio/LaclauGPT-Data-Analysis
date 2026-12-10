"""#228: the signifier is Saussurean, and only the important ones are extracted.

Two things are pinned here, because both are easy to lose:

* the ontology's `signifier` definition must be traceable to the *Course*, with locators that exist in the
  attached edition (Part/Chapter/Section — the EPUB has no folios, so a page number would be a fiction);
* the selection rule ("only the most important") is the project's, must be bounded, must ask for a basis, and
  must not let a signifier be called empty, floating or nodal at this stage.
"""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = REPO_ROOT / "multimodality" / "ontology" / "multimodal_social_semiotics_v1.yaml"
PROMPT = REPO_ROOT / "multimodality" / "system_prompts" / "mm_stage1_description.md"


def _terms() -> dict:
    return yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))["groups"]


def _signifier() -> dict:
    return _terms()["signifier"]


def test_the_signifier_is_defined_as_the_sound_image_not_the_word() -> None:
    definition = _signifier()["definition"]
    assert "sound-image" in definition
    assert "psychological imprint of the sound" in definition
    assert "not the material sound" in definition


def test_the_definition_cites_the_section_that_names_the_pair() -> None:
    definition = _signifier()["definition"]
    assert "Part One, Ch. I, §1" in definition
    assert "signifiant" in definition and "signifié" in definition


def test_the_definition_carries_the_differential_premise() -> None:
    assert "differences without positive terms" in _signifier()["definition"]
    assert "Part One, Ch. I, §4" in _signifier()["definition"]


def test_no_page_number_is_claimed_because_the_edition_has_none() -> None:
    """The EPUB has no printed folios. A page citation here would be invented."""
    source = next(item for item in _load()["sources"] if item["key"] == "saussure1916")
    assert "no printed folios" in source["cite"]
    assert "no page number is cited" in source["cite"]


def _load() -> dict:
    return yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))


def test_the_source_names_the_translation_actually_read() -> None:
    source = next(item for item in _load()["sources"] if item["key"] == "saussure1916")
    assert "Baskin" in source["cite"]
    assert "Columbia University Press" in source["cite"]


def test_the_selection_rule_is_bounded() -> None:
    policy = _signifier()["selection_policy"]
    assert "at most 8" in policy["bounded"]
    assert "omitted" in policy["bounded"], (
        "a cap without a count of what fell outside it hides the loss"
    )


def test_the_selection_rule_accepts_four_bases_and_names_them() -> None:
    bases = _signifier()["selection_policy"]["accepted_bases"]
    assert len(bases) == 4
    joined = " ".join(bases)
    for basis in ("recurrence", "chaining", "contestation", "thematisation"):
        assert basis in joined


def test_the_selection_rule_says_it_is_ours_not_saussure_s() -> None:
    provenance = _signifier()["selection_policy"]["provenance_of_rule"]
    assert "OURS" in provenance
    assert "no measure of importance" in provenance


def test_the_ontology_forbids_assigning_a_role_at_this_stage() -> None:
    forbidden = " ".join(_signifier()["forbidden_inferences"])
    assert "empty, floating or nodal" in forbidden
    assert "role candidates" in forbidden


def test_a_signifier_is_not_a_hashtag_or_a_manifesto_code() -> None:
    assert set(_signifier()["not_equivalent_to"]) >= {"hashtag", "manifesto_topic", "topic"}


def test_linguistic_value_is_a_term_with_its_own_citation() -> None:
    value = _terms()["linguistic_value"]
    assert "Part One, Ch. IV, §2" in value["definition"]
    assert "neighboring term has been modified" in value["definition"]
    assert "contrast set" in value["coding_note"]


def test_the_prompt_bounds_the_signifier_list() -> None:
    prompt = PROMPT.read_text(encoding="utf-8")
    assert "at most eight per artefact" in prompt


def test_the_prompt_asks_for_the_basis_and_lists_the_same_four() -> None:
    prompt = PROMPT.read_text(encoding="utf-8")
    for basis in ("recurrence", "chaining", "contestation", "thematisation"):
        assert basis in prompt
    assert (
        "state the\nbasis for selecting it" in prompt
        or "state the basis for selecting it" in prompt.replace("\n", " ")
    )


def test_the_prompt_forbids_the_role_and_the_merge() -> None:
    prompt = PROMPT.read_text(encoding="utf-8")
    assert "Do not call a signifier **empty**, **floating** or **nodal**" in prompt
    assert "not merged into either" in prompt


def test_the_prompt_says_the_rule_is_the_project_s_not_saussure_s() -> None:
    assert "the project's, not Saussure's" in PROMPT.read_text(encoding="utf-8")
