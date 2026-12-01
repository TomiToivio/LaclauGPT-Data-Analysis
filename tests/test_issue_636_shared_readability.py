"""Pin shared stage bookkeeping and capability resolution during refactoring."""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.stages.shared import PipelineContext, append_stage, enabled


@pytest.mark.parametrize("existing", [None, {"status": "failed"}, [{"status": "failed"}]])
def test_stage_history_preserves_prior_attempts(existing) -> None:
    record = CanonicalRecord(source_url="https://example.invalid/item")
    if existing is not None:
        record.intermediate.stage_outputs["summary"] = existing
    append_stage(record, "summary", {"status": "processed"})
    expected = [] if existing is None else [{"status": "failed"}]
    assert record.intermediate.stage_outputs["summary"] == [
        *expected,
        {"status": "processed"},
    ]


@pytest.mark.parametrize(
    ("config", "default", "expected"),
    [
        ({}, True, True),
        ({}, False, False),
        ({"multimodal": True}, False, True),
        ({"multimodal": True, "analysis": {"multimodal": False}}, True, False),
        ({"analysis": {"multimodal": {"enabled": False}}}, True, False),
        ({"analysis": {"multimodal": {}}}, True, True),
        ({"analysis": {"multimodal": {}}}, False, False),
    ],
)
def test_capability_precedence(config, default, expected) -> None:
    context = PipelineContext(project_config=config)
    assert enabled(context, "multimodal", default=default) is expected
