"""The EP24 envelope survives a complete core analysis untouched (#359).

My two earlier increments on this tracker stand alone: the lossless legacy round trip
(`ep24_compat/roundtrip.py`, PR #966) and the runtime proof that the core reaches a finished analysis with
the plugin surface unloaded (`test_issue359_core_runtime_isolation.py`, PR #969). They never meet. This is
the seam test, and it welds them at the only place that can actually fail.

A test that builds the envelope beside the pipeline and inspects it afterwards proves nothing: the core never
saw it. So the envelope is **carried inside the record** the pipeline processes
(`raw_capture["ep24_envelope"]`), and the assertions are made on the record that comes back out:

* the pipeline must not rewrite `raw_capture` — a normaliser that "cleans up" the capture is exactly the bug
  that loses a historical field, and it fails here;
* an unknown key inside the capture must not block the run — the carried payload is data the analysis happens
  not to read, which is the "absence/failure cannot block core" acceptance line;
* the payload must still round-trip exactly after the run, in both the generic and the AI26 profile.

Anti-vacuity: the core must produce stage output, and the carried envelope must still be present. A pipeline
that silently drops `raw_capture` fails loudly instead of passing because it never looked inside.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    MultimodalSummaryProposal,
    PipelineContext,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.ep24_compat.roundtrip import to_core, to_legacy
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse


class SequencedProvider:
    """Answers the core's calls with prepared proposals, recording what was asked."""

    def __init__(self, payloads: list) -> None:
        self.payloads = list(payloads)
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest) -> LLMResponse:
        self.requests.append(request)
        payload = self.payloads.pop(0)
        return LLMResponse(
            content=payload.model_dump_json(),
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model=request.model,
                resolved_model=request.model,
                actual_mode="local",
                actual_model=request.model,
                endpoint="fake",
            ),
        )


def _summary() -> MultimodalSummaryProposal:
    return MultimodalSummaryProposal(
        summary="A company presents a claim about artificial intelligence.",
        narrative="The item repeats the claim without independent verification.",
        claims=["Adoption is described as unavoidable."],
    )


def _discourse() -> DiscourseProposal:
    return DiscourseProposal(
        narrative="The demand is framed as settled rather than contested.",
        demands=[],
        chains=[],
        signifiers=[],
        subjects=[],
        affects=[],
        imaginaries=[],
    )


def _legacy_payload() -> dict:
    """A synthetic EP24-shaped payload: historical field names, mixed types, unknown columns."""
    return {
        "post_id": "synthetic-eu-0001",
        "author": "synteettinen_käyttäjä",
        "text": "Maahanmuutto ja työmarkkinat — kuka puhuu? 🇫🇮",
        "theme": "maahanmuutto",
        "topic": "työmarkkinat",
        "sentiment": "negatiivinen",
        "language": "fi",
        "date": "2019-04-01",
        "likes": 12,
        "shares": None,
        "unknown_historical_column": "preserved",
        "empty_list": [],
    }


def _record_with(envelope: dict) -> CanonicalRecord:
    """The canonical record carries the historical envelope in its capture, as a real ingest would."""
    return CanonicalRecord(
        source_url="https://example.invalid/envelope-through-core/1",
        raw_capture={"payload": {"synthetic": True, "ep24_envelope": envelope}},
        source={"platform": "synthetic", "created_at": datetime(2026, 9, 17, tzinfo=UTC)},
        content={"text": "Adoption of the AI platform is unavoidable, the company says."},
    )


def _run(profile: str, envelope: dict) -> CanonicalRecord:
    provider = SequencedProvider([_summary(), _discourse()])
    return run_canonical_pipeline(
        _record_with(envelope),
        provider=provider,
        context=PipelineContext(project_config={"project": profile}),
        project_profile=profile,
        model="gemma4:test",
    )


@pytest.mark.parametrize("profile", ["ai26", "generic"])
def test_the_carried_envelope_survives_a_full_core_run(profile: str):
    payload = _legacy_payload()
    envelope = to_core(payload, source_id="synthetic")

    result = _run(profile, envelope)

    assert result.intermediate.stage_outputs, (
        "the core produced no stages; survival would be vacuous"
    )
    carried = result.raw_capture.payload["ep24_envelope"]
    assert carried is not None, "the pipeline dropped the carried envelope from the capture"
    assert carried == envelope, "the pipeline rewrote the carried envelope"
    assert to_legacy(carried) == payload, (
        "the historical payload no longer round-trips after the run"
    )


@pytest.mark.parametrize("profile", ["ai26", "generic"])
def test_an_unknown_payload_in_the_capture_does_not_block_the_core(profile: str):
    """The carried history is data the analysis does not read; it must not stop the analysis."""
    result = _run(profile, to_core(_legacy_payload(), source_id="synthetic"))
    assert result.intermediate.stage_outputs


def test_types_and_nulls_survive_the_run():
    result = _run("ai26", to_core(_legacy_payload(), source_id="synthetic"))
    exported = to_legacy(result.raw_capture.payload["ep24_envelope"])
    assert type(exported["likes"]) is int
    assert exported["shares"] is None
    assert exported["empty_list"] == []
    assert exported["unknown_historical_column"] == "preserved"


def test_running_the_core_twice_does_not_accumulate_change():
    payload = _legacy_payload()
    envelope = to_core(payload, source_id="synthetic")
    first = _run("generic", envelope)
    second = _run("generic", first.raw_capture.payload["ep24_envelope"])
    assert to_legacy(second.raw_capture.payload["ep24_envelope"]) == payload
