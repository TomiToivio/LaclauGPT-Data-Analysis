import pytest
from multimodality.stage1_description import validate_description


def sample():
    return {
        "description": {
            "schema_version": "stage1.multimodal/1",
            "analysis": "Anonymous speaker discusses AI.",
            "assets": [
                {
                    "id": "a1",
                    "kind": "text",
                    "origin": "source",
                    "status": "available",
                    "sequence_position": None,
                    "duration_ms": None,
                }
            ],
            "evidence": [
                {
                    "id": "e1",
                    "asset_id": "a1",
                    "kind": "text",
                    "locator": "text:0-2",
                    "timing": "untimed",
                    "description": "AI",
                    "start_ms": None,
                    "end_ms": None,
                    "language": None,
                    "speaker": None,
                    "translation": None,
                    "derived_from": [],
                }
            ],
            "observations": [],
            "readings": [],
            "limitations": [],
            "unmapped": [],
        },
        "codebook_version": "1",
        "signifiers": [
            {
                "id": "s1",
                "evidence_ids": ["e1"],
                "codebook_id": "ai",
                "form": "AI",
                "form_kind": "source_words",
            }
        ],
        "actors": [
            {
                "id": "p1",
                "evidence_ids": ["e1"],
                "kind": "person",
                "description": "Anonymous speaker",
            }
        ],
        "actions": [
            {
                "id": "x1",
                "evidence_ids": ["e1"],
                "kind": "action",
                "description": "Discusses AI",
                "status": "reported",
                "actor_id": "p1",
            }
        ],
    }


def check(payload):
    base = sample()["description"]
    return validate_description(
        payload,
        approved_analysis=base["analysis"],
        trusted_manifest={k: base[k] for k in ("assets", "evidence")},
        codebook_version="1",
        approved_signifier_ids={"ai"},
        approved_public_person_ids=set(),
        approved_entity_ids=set(),
    )


def test_valid_anonymous_description():
    assert check(sample()).signifiers[0].codebook_id == "ai"


@pytest.mark.parametrize(
    "field,value",
    [
        ("codebook_id", "not-approved"),
        ("form", "invented"),
        ("evidence_ids", ["missing"]),
    ],
)
def test_bad_signifier(field, value):
    payload = sample()
    payload["signifiers"][0][field] = value
    with pytest.raises(ValueError):
        check(payload)


def test_refuse_unapproved_identity():
    payload = sample()
    payload["persons"] = [
        {"id": "person1", "evidence_ids": ["e1"], "public_identity_id": "unknown", "actor_id": "p1"}
    ]
    with pytest.raises(ValueError):
        check(payload)


def test_refuse_changed_manifest():
    payload = sample()
    payload["description"]["evidence"][0]["description"] = "changed"
    with pytest.raises(ValueError):
        check(payload)


def test_refuse_unknown_action_target():
    payload = sample()
    payload["actions"][0]["target_id"] = "unknown"
    with pytest.raises(ValueError):
        check(payload)
