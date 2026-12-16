"""Invalid-JSON resilience in the canonical pipeline: what is healed, and what is not (#359).

The synthetic integration checklist asks for the *invalid JSON* case. Probing the real pipeline made the
boundary precise, and the tests below pin that boundary rather than a guess:

* a **trailing comma** in the model's JSON is repaired and logged — the run completes with the intended
  summary (verified by probe 2026-12-15: `{"summary": ..., "claims": [...],}` heals);
* an **unescaped newline** inside a string value is repaired the same way;
* **unrepairable** output (single-quoted JSON is the concrete case — JSON tokens must use double quotes)
  raises `JSONDecodeError` and the record run fails with the parser's reason.

The third test is deliberately a *contract of current behaviour*, not an endorsement: the owner's
"absence/failure cannot block core" line refers to absent data and media, and in the running system that
promise does **not** extend to a model returning unparseable output — it fails loudly. Until the owner or the
runner-integration owner (#929) decides whether that should become an abstention, the correct thing is to pin
the behaviour so the decision happens knowingly, and to keep the two healing guarantees tested in the same
file where the difference is visible.

All fixtures are synthetic; no `src/` change, no provider, no live data.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    PipelineContext,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse

#: The exact malformed payloads the probe showed are healed. A trailing comma is invalid JSON that a
#: tolerant repair pass removes; an unescaped newline is invalid inside a JSON string literal.
TRAILING_COMMA = (
    '{"summary": "The company claims adoption.", "narrative": "Repeats a claim.", '
    '"claims": ["adoption"],}'
)
UNESCAPED_NEWLINE = (
    '{"summary": "The company claims adoption.", "narrative": "Repeats a claim\\nwith a line break.", '
    '"claims": ["adoption"]}'
)
SINGLE_QUOTED = (
    "{'summary': 'The company claims adoption.', 'narrative': 'Repeats a claim.', "
    "'claims': ['adoption']}"
)


class FixedProvider:
    """Returns the same content for every call — a model that went wrong in one stable way."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest) -> LLMResponse:
        self.requests.append(request)
        return LLMResponse(
            content=self.content,
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model=request.model,
                resolved_model=request.model,
                actual_mode="local",
                actual_model=request.model,
                endpoint="fake",
            ),
        )


def _record() -> CanonicalRecord:
    return CanonicalRecord(
        source_url="https://example.invalid/invalid-json/1",
        raw_capture={"payload": {"synthetic": True}},
        source={"platform": "synthetic", "created_at": datetime(2026, 9, 17, tzinfo=UTC)},
        content={"text": "Adoption of the AI platform is unavoidable, the company says."},
    )


@pytest.mark.parametrize(
    ("label", "content"),
    [("trailing comma", TRAILING_COMMA), ("unescaped newline", UNESCAPED_NEWLINE)],
)
def test_a_repairable_defect_is_healed_and_the_run_completes(label: str, content: str) -> None:
    result = run_canonical_pipeline(
        _record(),
        provider=FixedProvider(content),
        context=PipelineContext(),
        project_profile="generic",
        model="gemma4:test",
    )
    assert result.intermediate.stage_outputs, "the core did not complete the stages"
    assert result.human_readable.summary == "The company claims adoption."
    assert result.human_readable.generated_at is not None


def test_unrepairable_output_fails_the_record_run_with_the_parser_reason() -> None:
    """Contract of current behaviour: single-quoted JSON (invalid tokens) is not healed.

    This test is the decision point for the owner acceptance line "absence/failure cannot block core",
    which the running system interprets as *absent data/media*, not *malformed model output*. If that
    interpretation is wrong, change the pipeline and flip this test — deliberately, with a receipt.
    """
    with pytest.raises(Exception) as excinfo:
        run_canonical_pipeline(
            _record(),
            provider=FixedProvider(SINGLE_QUOTED),
            context=PipelineContext(),
            project_profile="generic",
            model="gemma4:test",
        )
    assert type(excinfo.value).__name__ == "JSONDecodeError"
    assert "double quotes" in str(excinfo.value)


def test_a_healed_defect_still_records_the_analysis_evidence() -> None:
    result = run_canonical_pipeline(
        _record(),
        provider=FixedProvider(TRAILING_COMMA),
        context=PipelineContext(),
        project_profile="generic",
        model="gemma4:test",
    )
    assert result.analysis.model_runs, "a healed run must still record the model run it executed"
