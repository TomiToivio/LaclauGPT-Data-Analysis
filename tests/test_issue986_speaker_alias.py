"""Only the optional statement adapter accepts the speaker spelling variant."""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.dna_statement_coding import (
    DNAEntityCandidate,
    DNAStatementBatch,
    DNAStatementCandidate,
)


def row(**overrides):
    return {
        "concept": {"label": "Synthetic proposal"},
        "evidence_text": "A proposal was discussed.",
        "agreement_status": "not applicable",
        **overrides,
    }


@pytest.mark.parametrize("role", ["person", "organization"])
@pytest.mark.parametrize(
    "speaker",
    [
        {"label": "Fixture"},
        {"name": " Fixture "},
        {"label": "Fixture", "name": " Fixture "},
        {"label": None, "name": "Fixture"},
    ],
)
def test_unambiguous_name_preserves_taxonomy_and_schema(role, speaker):
    source = {"statements": [row(**{role: {"id": "a", **speaker}})]}
    before = deepcopy(source)
    result = DNAStatementBatch.model_validate(source)
    assert source == before
    statement = result.statements[0]
    assert statement.model_dump()[role] == {"id": "a", "label": "Fixture"}
    assert statement.agreement_status == "not_applicable"
    assert set(DNAEntityCandidate.model_json_schema()["properties"]) == {"id", "label"}


@pytest.mark.parametrize("actor", [{"label": "A", "name": "B"}, {"name": ["A"]}])
def test_invalid_alias_remains_an_error_even_with_another_missing_speaker(actor):
    with pytest.raises(ValidationError):
        DNAStatementBatch.model_validate({"statements": [row(), row(person=actor)]})


def test_mixed_batch_abstains_only_on_unattributed_rows():
    result = DNAStatementBatch.model_validate(
        {
            "statements": [row(), row(person={"name": "A"}), row(organization={"id": "opaque"})],
            "abstentions": ["existing reason"],
        }
    )
    assert len(result.statements) == 1
    assert list(result.indexed_statements()) == [(2, result.statements[0])]
    assert result.statements[0].person.label == "A"
    assert result.abstentions == [
        "existing reason",
        "statement 1: missing speaker",
        "statement 3: missing speaker",
    ]
    with pytest.raises(ValidationError, match="person or organization speaker"):
        DNAStatementCandidate.model_validate(row())


@pytest.mark.parametrize("invalid", [{}, row(concept={"name": "B"}), row(agreement_status="coded")])
def test_other_contract_errors_cannot_turn_into_abstentions(invalid):
    with pytest.raises(ValidationError):
        DNAStatementBatch.model_validate({"statements": [invalid]})
