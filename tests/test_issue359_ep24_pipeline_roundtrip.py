"""EP24 compatibility profile: the *pipeline-level* round trip (#359).

Companion to PR #966, which guarantees the *envelope* module
(`ep24_compat/roundtrip.py`) returns a legacy payload exactly as it left. This
test covers the other surface: what happens to a legacy EP24 record when it is
actually run through the canonical pipeline core.

Owner acceptance item: "explicit EP24 compatibility profile round trip … no loss
of existing fields". The `ep24_compat` contract module is review-only and inert;
this test covers the other half — that a legacy EP24 record with historical
fields can pass through the real `run_canonical_pipeline` core without losing
or rewriting anything, and without calling any optional method.

Measured behaviour this test pins (2026-12-15, main c2b8367):

* the compatibility writer fills the historical EP24 column set
  (`research_record.LEGACY_RESEARCH_COLUMNS`) into `legacy` with ``setdefault``
  semantics — a present legacy value is never overwritten, and a missing column
  becomes ``""``;
* an explicit ``None`` in the legacy layer stays ``None`` (nothing invented);
* the core makes exactly two LLM calls (Stage 1 + Stage 2; no Phase-3 plugin);
* a re-run differs only in the run-time timestamps embedded in the researcher
  report (``started_at`` / ``completed_at``); substantive outputs are identical.

Synthetic data only; no empirical validity claim.
"""

from __future__ import annotations

import copy
import re
from datetime import UTC, datetime

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    DiscursiveElement,
    MultimodalSummaryProposal,
    PipelineContext,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse
from laclaugpt_data_analysis.research_record import LEGACY_RESEARCH_COLUMNS

TEXT = "Eduskunta vaatii, että tekoälyn käyttöä säännellään demokraattisesti."

#: Historical EP24 values as they exist in the legacy corpus. Every one of them
#: must survive the core run untouched, including the explicit null.
LEGACY = {
    "whisperResult": "legacy transcript from the original EP24 run",
    "frame_analysis_1": "legacy visual note, step 3",
    "ep24_stage": "step6",
    "old_country": "FI",
    "legacy_nullable": None,
    "step9_rdf_ref": "laclaugpt_ep2024_reprocess_finland_posts#1",
}

RAW_PAYLOAD = {
    "unknown_collector_field": "must survive",
    "nested": {"platform_id": "7234", "collected_by": "mobile"},
}

TIMESTAMP = re.compile(r'"[a-z_]*_at": "[^"]+"')  # run-time provenance stamps


class SequencedProvider:
    """Deterministic local fake provider: returns payloads in order, records calls."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest) -> LLMResponse:
        self.requests.append(request)
        payload = self.payloads.pop(0)
        return LLMResponse(
            content=payload.model_dump_json(),
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model="fake-model",
                resolved_model="fake-model",
                actual_mode="local",
                actual_model="fake-model",
                endpoint="fake",
            ),
        )


def legacy_ep24_record() -> CanonicalRecord:
    return CanonicalRecord(
        source_url="https://example.invalid/ep24/legacy/1",
        raw_capture={"payload": copy.deepcopy(RAW_PAYLOAD)},
        source={
            "platform": "tiktok",
            "author": "Legacy EP24 actor",
            "created_at": datetime(2024, 5, 26, 9, 30, tzinfo=UTC),
            "raw_metadata": {"collector_native": 42, "country": "FI"},
        },
        content={"title": "Legacy EP24 item", "text": TEXT},
        legacy=copy.deepcopy(LEGACY),
    )


def fake_payloads():
    summary = MultimodalSummaryProposal(
        summary="Synthetic EP24 summary",
        narrative="A synthetic Finnish debate about democratic control of AI.",
        topics=["AI regulation"],
        entities=["Eduskunta"],
    )
    discourse = DiscourseProposal(
        demands=[
            DiscursiveElement(
                label="democratic AI regulation",
                evidence=[TEXT],
                confidence=0.7,
            )
        ],
        populist=False,
        non_populist_reason="No constitutive Us/Frontier pair is evidenced.",
        abstentions=["No empty signifier finding at document level."],
    )
    return [summary, discourse]


def _run(record: CanonicalRecord):
    provider = SequencedProvider(fake_payloads())
    result = run_canonical_pipeline(
        record,
        provider=provider,
        context=PipelineContext(
            project_context="EP24 compatibility profile",
            source_context="Synthetic legacy EP24 source",
            situational_context="Synthetic",
            memory_context="Synthetic",
        ),
        model="fake-model",
        project_profile="ep24",
    )
    return result, provider


def test_ep24_original_legacy_values_survive_the_core_run():
    record = legacy_ep24_record()
    result, _ = _run(record)

    # Every historical key keeps its exact value — setdefault never overwrites.
    for key, value in LEGACY.items():
        assert result.legacy[key] == value, key
    # An explicit null stays null: an absent value is never invented.
    assert result.legacy["legacy_nullable"] is None

    # Source identity, payload and metadata are untouched.
    assert result.raw_capture.payload == RAW_PAYLOAD
    assert result.source.author == "Legacy EP24 actor"
    assert result.source.created_at == datetime(2024, 5, 26, 9, 30, tzinfo=UTC)
    assert result.source_url == "https://example.invalid/ep24/legacy/1"


def test_ep24_compatibility_layer_fills_the_full_historical_column_set():
    result, _ = _run(legacy_ep24_record())

    # The compatibility export carries every historical EP24 column: missing
    # ones become "", present ones keep their value (checked in the test above).
    for column in LEGACY_RESEARCH_COLUMNS:
        assert column in result.legacy, column
    # The layer is additive: it grew from the six incoming keys, none dropped.
    assert len(result.legacy) > len(LEGACY)


def test_ep24_core_only_run_makes_exactly_the_two_core_calls():
    _, provider = _run(legacy_ep24_record())
    assert len(provider.requests) == 2  # Stage 1 + Stage 2, no optional methods


def test_ep24_run_records_core_receipts_and_no_plugin_results():
    result, _ = _run(legacy_ep24_record())

    for stage_name in ("multimodal_synthesis", "discourse_analysis"):
        entry = result.intermediate.stage_outputs[stage_name][0]
        assert isinstance(entry["rendered_prompt_sha256"], str)
        assert len(entry["rendered_prompt_sha256"]) == 64

    assert not result.analysis.plugin_results


def _substantive(markdown: str) -> str:
    """Drop run-time timestamps; everything else must be identical on a re-run."""
    return TIMESTAMP.sub('"<timestamp>"', markdown or "")


def test_ep24_round_trip_is_idempotent():
    first, p1 = _run(legacy_ep24_record())
    second, p2 = _run(legacy_ep24_record())

    assert len(p1.requests) == len(p2.requests) == 2
    assert first.human_readable.summary == second.human_readable.summary

    # Historical values are stable across re-runs.
    for key, value in LEGACY.items():
        assert first.legacy[key] == second.legacy[key] == value, key

    # Substantive output is identical; only the embedded run timestamps differ.
    assert _substantive(first.legacy["human_readable_markdown"]) == _substantive(
        second.legacy["human_readable_markdown"]
    )
    # Rendered prompts are identical apart from the embedded run timestamps.
    for r1, r2 in zip(p1.requests, p2.requests, strict=True):
        assert _substantive(r1.user) == _substantive(r2.user)
    assert list(first.intermediate.stage_outputs) == list(second.intermediate.stage_outputs)


def test_historical_multimodal_projection_is_not_replaced():
    item = legacy_ep24_record()
    original = {"nested": [None, False, "preserved"]}
    item.legacy["multimodal_compatibility"] = copy.deepcopy(original)
    result, provider = _run(item)
    assert result.legacy["multimodal_compatibility"] == original
    assert len(provider.requests) == 2
