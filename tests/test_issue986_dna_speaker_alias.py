"""#986: the optional DNA speaker adapter normalises the unambiguous ``name`` alias.

The DNA statement schema names a speaker's surface form ``label``. The live optional
adapter sometimes received the same object with ``name`` instead and hard-failed at
validation. These tests pin the bounded output-boundary normalisation: fill a missing
label from ``name``, collapse a matching pair, reject a disagreeing pair, and never
fabricate a speaker that was not there.

The locked prompt, the canonical schema and the default pipeline are unchanged; the
taxonomy-tolerance regression proves the alias path still goes through the existing
taxonomy normalisation (#299/#342).
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.dna_statement_coding import (
    DNAEntityCandidate,
    DNAStatementBatch,
    DNAStatementCandidate,
)


def _statement_payload(**speaker: object) -> dict[str, object]:
    return {
        "person": speaker.get("person"),
        "organization": speaker.get("organization"),
        "concept": {"id": "pause-ai", "label": "AI development should be paused"},
        "agreement": True,
        "agreement_status": "coded",
        "evidence_text": "AI development should be paused.",
    }


def test_name_alias_fills_missing_label_on_a_speaker_object() -> None:
    candidate = DNAEntityCandidate.model_validate({"name": "Ada Lovelace", "id": "ada-1"})
    assert candidate.label == "Ada Lovelace"
    assert candidate.id == "ada-1"


def test_statement_accepts_a_person_speaker_with_name_alias() -> None:
    statement = DNAStatementCandidate.model_validate(
        _statement_payload(person={"name": "Ada Lovelace"})
    )
    assert statement.person is not None
    assert statement.person.label == "Ada Lovelace"


def test_statement_accepts_an_organization_speaker_with_name_alias() -> None:
    statement = DNAStatementCandidate.model_validate(
        _statement_payload(organization={"name": "Greenpeace"})
    )
    assert statement.organization is not None
    assert statement.organization.label == "Greenpeace"


def test_batch_validates_statements_that_use_the_name_alias() -> None:
    batch = DNAStatementBatch.model_validate(
        {"statements": [_statement_payload(person={"name": "Ada Lovelace"})]}
    )
    assert batch.statements[0].person is not None
    assert batch.statements[0].person.label == "Ada Lovelace"


def test_matching_label_and_name_collapse_to_one_speaker_label() -> None:
    candidate = DNAEntityCandidate.model_validate({"label": "Ada Lovelace", "name": "Ada Lovelace"})
    assert candidate.label == "Ada Lovelace"


def test_disagreeing_label_and_name_are_rejected_instead_of_guessed() -> None:
    with pytest.raises(ValidationError, match="disagree"):
        DNAEntityCandidate.model_validate({"label": "Ada Lovelace", "name": "Grace Hopper"})


def test_blank_name_alias_does_not_fabricate_a_speaker() -> None:
    candidate = DNAEntityCandidate.model_validate({"name": "   "})
    assert candidate.label is None
    with pytest.raises(ValidationError, match="requires a person or organization speaker"):
        DNAStatementCandidate.model_validate(_statement_payload(person={"name": "  "}))


def test_missing_speaker_remains_the_existing_abstention_case() -> None:
    with pytest.raises(ValidationError, match="requires a person or organization speaker"):
        DNAStatementCandidate.model_validate(_statement_payload())


def test_alias_path_keeps_taxonomy_tolerance_working() -> None:
    statement = DNAStatementCandidate.model_validate(
        {
            **_statement_payload(person={"name": "Ada Lovelace"}),
            "agreement_status": "not applicable",
            "agreement": None,
        }
    )
    assert statement.person is not None
    assert statement.person.label == "Ada Lovelace"
    assert statement.agreement_status == "not_applicable"
