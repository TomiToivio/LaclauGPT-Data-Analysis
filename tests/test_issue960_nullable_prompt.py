"""Synthetic regression for the shared transport, not a change to scientific coding."""

import json

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.llm.structured_output import (
    build_structured_prompt,
    parse_structured,
)
from laclaugpt_data_analysis.stages.proposals import DiscourseProposal


def test_nullable_satisfaction_source_is_shown_as_null() -> None:
    prompt = build_structured_prompt("Analyse the source.", DiscourseProposal)
    assert '"satisfaction_source": null' in prompt
    assert "only when its schema permits null" in prompt
    assert "never null" not in prompt


def test_absent_source_is_valid_but_invented_enum_remains_invalid() -> None:
    demand = {"label": "Rent freeze", "satisfaction": "not_recorded"}
    payload = {"demands": [dict(demand, satisfaction_source=None)]}
    result = parse_structured(json.dumps(payload), DiscourseProposal)
    assert result.demands[0].satisfaction == "not_recorded"
    assert result.demands[0].satisfaction_source is None

    payload["demands"][0]["satisfaction_source"] = "not_recorded"
    with pytest.raises(ValidationError):
        parse_structured(json.dumps(payload), DiscourseProposal)
