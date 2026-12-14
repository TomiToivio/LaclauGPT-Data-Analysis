"""Runner-level RAG states and resume through the real pipeline (#929).

`test_issue929_source_to_result_fakes.py` pins the source-to-result path with
RAG off by default and idempotency across two fresh records. This file pins the
remaining runner-integration states the #929 checklist names: RAG on, RAG
denied (a refusal must stay distinguishable from "never asked"), and resume /
reprocessing against the *same* record, where `append_stage` is deliberately
append-only so a retry stays visible.

All tests use a deterministic local fake provider; no network, no model, and
no changes to `src/`.
"""

from __future__ import annotations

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


def synthetic_record(
    source_url: str = "https://example.invalid/item/1",
) -> CanonicalRecord:
    return CanonicalRecord(
        source_url=source_url,
        raw_capture={"payload": {"unknown_collector_field": "must survive"}},
        source={
            "platform": "synthetic",
            "author": "Researcher Example",
            "created_at": datetime(2026, 9, 16, 8, 0, tzinfo=UTC),
            "raw_metadata": {"collector_native": 42},
        },
        content={"title": "Synthetic AI debate", "text": "AI should serve democratic society."},
        legacy={"whisperResult": "legacy transcript"},
    )


def fake_payloads(demand_label: str = "democratic control") -> list:
    summary = MultimodalSummaryProposal(
        summary="Human-readable synthetic summary",
        narrative="A synthetic debate about democratic control of AI.",
        topics=["AI governance"],
        entities=["Synthetic Lab"],
    )
    discourse = DiscourseProposal(
        demands=[
            DiscursiveElement(
                label=demand_label,
                evidence=["AI should serve democratic society."],
                confidence=0.8,
            )
        ],
        nodal_point_candidates=[
            DiscursiveElement(
                label="AI", evidence=["AI should serve democratic society."], confidence=0.7
            )
        ],
        formation_candidates=[
            DiscursiveElement(
                label="democratic AI project",
                evidence=["AI should serve democratic society."],
                confidence=0.4,
            )
        ],
        imaginary_candidates=[
            DiscursiveElement(
                label="democratically governed AI",
                evidence=["AI should serve democratic society."],
                confidence=0.4,
            )
        ],
        populist=False,
        non_populist_reason="No constitutive Us/Frontier pair is evidenced.",
        abstentions=["No empty signifier finding at document level."],
    )
    return [summary, discourse]


def _run(
    record: CanonicalRecord,
    *,
    demand_label: str = "democratic control",
    rag_context: str = "",
    rag_provenance: list[str] | None = None,
):
    provider = SequencedProvider(fake_payloads(demand_label))
    provenance = {"rag": rag_provenance} if rag_provenance is not None else None
    result = run_canonical_pipeline(
        record,
        provider=provider,
        context=PipelineContext(
            project_context="AI26 public methodological profile",
            source_context="Synthetic source codebook entry",
            situational_context="Latest daily summary",
            memory_context="Canonical signifier: AI",
            rag_context=rag_context,
            provenance=provenance or {},
        ),
        model="fake-model",
        project_profile="ai26",
    )
    return result, provider


def _rendered(provider: SequencedProvider) -> str:
    return "\n".join(request.user for request in provider.requests)


def _discourse_entry(record: CanonicalRecord) -> dict:
    return record.intermediate.stage_outputs["discourse_analysis"][-1]


def test_rag_on_renders_retrieved_text_without_inventing_none():
    """RAG on: the retrieved passage is visible in [RAG CONTEXT] and is not 'none'."""
    retrieved = "Retrieved context, not evidence: a synthetic retrieved passage."
    record, provider = _run(synthetic_record(), rag_context=retrieved)

    rendered = _rendered(provider)
    assert "[RAG CONTEXT]" in rendered
    assert retrieved in rendered
    assert "(none available)" not in rendered


def test_rag_denied_is_recorded_on_the_receipt_as_a_real_state():
    """Denied != off: a refusal survives in the receipt even when nothing was retrieved."""
    # Asked and refused: the caller records the refusal; the model must still see an
    # honest empty body, never a fabricated passage.
    record, provider = _run(
        synthetic_record(),
        rag_provenance=["denied: retrieval policy refused"],
    )
    rendered = _rendered(provider)
    assert "(none available)" in rendered  # no fabricated retrieval reaches the model
    assert "Retrieved context, not evidence" not in rendered

    # But the receipt says the question was asked: the refusal is a state, not silence.
    provenance = _discourse_entry(record)["context_provenance"]["rag"]
    assert provenance == ["denied: retrieval policy refused"]


def test_rag_off_leaves_no_denial_marker_on_the_receipt():
    """Off: no 'rag' provenance at all — distinguishable from 'asked and refused'."""
    record, _ = _run(synthetic_record())
    provenance = _discourse_entry(record)["context_provenance"]["rag"]
    assert provenance == []


def test_rerun_on_the_same_record_appends_history_and_keeps_the_latest_reading():
    """Resume: a retry is visible as a new stage entry, never an overwrite or a duplicate."""
    record = synthetic_record()
    _run(record)
    _run(record)

    # Append-only audit trail: exactly two entries for each runnable stage.
    for stage in ("multimodal_synthesis", "discourse_analysis", "postprocess", "discourse_graph"):
        assert len(record.intermediate.stage_outputs[stage]) == 2, stage

    # The analysis holds one demand, not one per run.
    assert [d.label for d in record.analysis.demands] == ["democratic control"]


def test_reprocessing_with_a_changed_payload_changes_the_reading():
    """Reprocess: a genuinely different reading replaces the old one, history intact."""
    record = synthetic_record()
    _run(record, demand_label="democratic control")
    _run(record, demand_label="popular control")

    assert [d.label for d in record.analysis.demands] == ["popular control"]
    assert len(record.intermediate.stage_outputs["discourse_analysis"]) == 2
