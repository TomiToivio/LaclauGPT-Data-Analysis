"""#228: Stage 1 now produces terminology, and the rules that hold it together are enforced.

The JSON schema can require fields and evidence; the relations *between* items — an action naming an
actor, an affect belonging to an actor, a grassroots person being anonymised, a candidate having a
codebook id — are only checkable in the Pydantic model, so they are tested here.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from multimodality.stage1_output import Stage1OutputV2
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = REPO_ROOT / "multimodality" / "ontology" / "multimodal_social_semiotics_v1.yaml"
SCHEMA = REPO_ROOT / "multimodality" / "schemas" / "mm_analysis_v1.json"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "mm_analysis_synthetic_v1.json"
PROMPT = REPO_ROOT / "multimodality" / "system_prompts" / "mm_stage1_description.md"

NEW_TERMS = (
    "signifier",
    "sign_type",
    "empty_signifier_candidate",
    "actor",
    "action",
    "affect",
    "person",
    "entity",
)

TERMINOLOGY = {
    "signifiers": [
        {
            "surface": "the bill",
            "signified": "the cost of electricity",
            "sign_type": "index",
            "modes": ["writing"],
            "text_convertible": True,
            "codebook_entry_id": "energy_prices",
            "empty_signifier_candidate": True,
            "evidence": ["ev-1"],
        },
        {
            "surface": "a cold blue cast",
            "signified": "distance from the viewer",
            "sign_type": "symbol",
            "modes": ["image"],
            "text_convertible": False,
            "codebook_entry_id": None,
            "empty_signifier_candidate": False,
            "evidence": ["ev-1"],
        },
    ],
    "actors": [
        {"actor_id": "a1", "label": "the speaker", "actor_type": "person", "evidence": ["ev-1"]},
        {
            "actor_id": "a2",
            "label": "the electricity company",
            "actor_type": "organisation",
            "evidence": ["ev-1"],
        },
    ],
    "actions": [
        {
            "action_id": "ac1",
            "actor_id": "a1",
            "predicate": "raises a hand",
            "target": None,
            "affect_ids": ["af1"],
            "evidence": ["ev-1"],
        },
        {
            "action_id": "ac2",
            "actor_id": "a2",
            "predicate": "raises prices",
            "target": "households",
            "affect_ids": [],
            "evidence": ["ev-1"],
        },
    ],
    "affects": [
        {
            "affect_id": "af1",
            "actor_id": "a1",
            "display": "voice rises and stops",
            "evidence": ["ev-1"],
        }
    ],
    "persons": [
        {
            "person_id": "p1",
            "name": None,
            "role": "unidentified participant",
            "arena": "grassroots",
            "anonymised": True,
            "evidence": ["ev-1"],
        }
    ],
    "entities": [{"surface": "electricity bill", "entity_type": "product", "evidence": ["ev-1"]}],
}


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


@pytest.fixture()
def record(schema: dict) -> dict:
    """The existing synthetic record, with Stage 1 carrying terminology."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload["stages"]["stage1_description"]["terminology"] = copy.deepcopy(TERMINOLOGY)
    return payload


# --------------------------------------------------------------------------- ontology


def test_the_six_categories_exist_with_a_source_and_an_evidence_rule() -> None:
    ontology = yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))
    sources = {source["key"] for source in ontology["sources"]}
    assert {"saussure1916", "peirce1931", "latour2005"} <= sources
    for term_id in NEW_TERMS:
        term = ontology["groups"][term_id]
        assert term["definition"].strip(), f"{term_id} has no definition"
        assert term["evidence_required"], f"{term_id} states no evidence requirement"
        assert set(term["sources"]) <= sources, f"{term_id} cites an unknown source"


def test_the_new_terms_do_not_masquerade_as_their_imported_neighbours() -> None:
    ontology = yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))
    guards = {
        "actor": "person",
        "action": "vector",
        "affect": "displayed_affect",
        "signifier": "empty_signifier_candidate",
        "entity": "person",
    }
    for term_id, neighbour in guards.items():
        assert neighbour in ontology["groups"][term_id].get("not_equivalent_to", []), (
            f"{term_id} does not distinguish itself from {neighbour}"
        )


# --------------------------------------------------------------------------- schema


def test_a_record_with_terminology_validates(schema: dict, record: dict) -> None:
    jsonschema.validate(record, schema)


def test_terminology_without_evidence_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    del broken["stages"]["stage1_description"]["terminology"]["actors"][0]["evidence"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_an_invented_sign_type_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    broken["stages"]["stage1_description"]["terminology"]["signifiers"][0]["sign_type"] = "metaphor"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_an_invented_actor_type_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    broken["stages"]["stage1_description"]["terminology"]["actors"][0]["actor_type"] = "spirit"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_a_record_without_terminology_still_validates(schema: dict) -> None:
    """Previously stored Stage 1 blocks keep validating: the new block is optional in the schema."""
    jsonschema.validate(json.loads(FIXTURE.read_text(encoding="utf-8")), schema)


# --------------------------------------------------------------------------- Pydantic model


def _model_payload(terminology: dict) -> dict:
    return {
        "schema_version": "stage1.multimodal/2",
        "analysis": "a description",
        "assets": [
            {
                "id": "as1",
                "kind": "video",
                "origin": "upload",
                "status": "available",
                "duration_ms": 14000,
            }
        ],
        "evidence": [
            {
                "id": "ev-1",
                "asset_id": "as1",
                "kind": "video_interval",
                "locator": "0-6.5s",
                "start_ms": 0,
                "end_ms": 6500,
                "timing": "measured",
                "description": "the speaker faces the camera",
            }
        ],
        "observations": [
            {
                "id": "o1",
                "mode": "voice_quality",
                "text": "the voice rises",
                "evidence_ids": ["ev-1"],
            }
        ],
        "readings": [
            {
                "id": "r1",
                "kind": "social_semiotic",
                "claim": "the frontal framing addresses the viewer",
                "observation_ids": ["o1"],
            }
        ],
        "terminology": terminology,
        "limitations": [],
        "unmapped": [],
    }


def test_the_model_accepts_a_coherent_terminology_block() -> None:
    parsed = Stage1OutputV2.model_validate(_model_payload(copy.deepcopy(TERMINOLOGY)))
    assert len(parsed.terminology.actions) == 2
    assert parsed.terminology.signifiers[1].text_convertible is False


def test_an_action_naming_an_unknown_actor_is_rejected() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["actions"][0]["actor_id"] = "a99"
    with pytest.raises(ValidationError, match="unknown actor"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_an_affect_cited_by_an_action_must_exist() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["actions"][0]["affect_ids"] = ["af-missing"]
    with pytest.raises(ValidationError, match="unknown affects"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_a_grassroots_person_must_be_anonymised() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["persons"][0]["anonymised"] = False
    with pytest.raises(ValidationError, match="grassroots"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_an_anonymised_person_carries_no_name() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["persons"][0]["name"] = "Matti Meikäläinen"
    with pytest.raises(ValidationError, match="carries no name"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_a_candidate_without_a_codebook_entry_is_rejected() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["signifiers"][0]["codebook_entry_id"] = None
    with pytest.raises(ValidationError, match="codebook_entry_id"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_a_non_text_convertible_signifier_cannot_be_a_candidate() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["signifiers"][1]["empty_signifier_candidate"] = True
    terminology["signifiers"][1]["codebook_entry_id"] = "made_up"
    with pytest.raises(ValidationError, match="text-convertible"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_terminology_must_cite_evidence_that_exists() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["actors"][0]["evidence"] = ["ev-ghost"]
    with pytest.raises(ValidationError, match="unknown evidence"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


def test_duplicate_ids_across_groups_are_rejected() -> None:
    terminology = copy.deepcopy(TERMINOLOGY)
    terminology["persons"][0]["person_id"] = "a1"
    with pytest.raises(ValidationError, match="unique"):
        Stage1OutputV2.model_validate(_model_payload(terminology))


# --------------------------------------------------------------------------- prompt


def test_the_prompt_asks_for_terminology_and_states_the_legacy_mapping() -> None:
    text = PROMPT.read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "terminology" in flat
    assert "empty signifier candidates" in flat
    assert "Topics" in flat and "Themes" in flat, (
        "the legacy Topic/Theme equivalence must be stated"
    )
    assert "codebook_entry_id" in flat
    assert "anonymised" in flat, "the grassroots rule must be in the prompt"
    assert "multimodality/schemas/mm_analysis_v1.json" in text
    assert "## Rules" in text
    assert "No prose outside the JSON" in text
