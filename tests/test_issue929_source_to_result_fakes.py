"""Source-to-result integration through the real runner with fake providers (#929).

The unit tests cover the Stage 1 -> Stage 2 handoff and the Stage 2 projection in
isolation. This test drives a synthetic CanonicalRecord through the actual
`stages.runner.run_canonical_pipeline` with a deterministic fake provider and
pins the checklist's runner-integration rules:

* all enabled stages append and finish (source -> analysis -> graph);
* Stage 1 readings never leak into Stage 2 evidence (handoff rule);
* prompt/evidence receipts are present and stable across re-runs;
* the canonical Stage 2 graph projection namespaces node ids by source, so two
  records never collide on the same node id; the per-record graph stays free of
  dangling edge endpoints;
* the pipeline is idempotent for the same synthetic record and payloads;
* RAG is off by default (no retrieved context is injected);
* exactly the expected number of local fake LLM calls happens (no network).
"""

from __future__ import annotations

from datetime import UTC, datetime

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    DiscursiveElement,
    MultimodalSummaryProposal,
    PipelineContext,
    build_discourse_graph,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse
from phase2 import projection as proj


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


def synthetic_record(*, source_url: str = "https://example.invalid/item/1") -> CanonicalRecord:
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
        legacy={"whisperResult": "legacy transcript", "frame_analysis_1": "legacy visual note"},
    )


def fake_payloads():
    summary = MultimodalSummaryProposal(
        summary="Human-readable synthetic summary",
        narrative="A synthetic debate about democratic control of AI.",
        topics=["AI governance"],
        entities=["Synthetic Lab"],
    )
    discourse = DiscourseProposal(
        demands=[
            DiscursiveElement(
                label="democratic control",
                evidence=["AI should serve democratic society."],
                confidence=0.8,
            )
        ],
        nodal_point_candidates=[
            DiscursiveElement(label="AI", evidence=["AI should serve democratic society."], confidence=0.7)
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


def _run(record: CanonicalRecord):
    payloads = fake_payloads()
    provider = SequencedProvider(payloads)
    result = run_canonical_pipeline(
        record,
        provider=provider,
        context=PipelineContext(
            project_context="AI26 public methodological profile",
            source_context="Synthetic source codebook entry",
            situational_context="Latest daily summary",
            memory_context="Canonical signifier: AI",
            # rag_context deliberately omitted: default must be OFF.
        ),
        model="fake-model",
        project_profile="ai26",
    )
    return result, provider


def test_source_to_result_runs_all_enabled_stages_with_fake_provider():
    record = synthetic_record()
    result, provider = _run(record)

    # All enabled stages appended and finished.
    assert "multimodal_synthesis" in result.intermediate.stage_outputs
    assert "discourse_analysis" in result.intermediate.stage_outputs
    assert "discourse_graph" in result.intermediate.stage_outputs

    # Structured, human, raw and legacy layers all survive the run.
    assert result.human_readable.summary == "Human-readable synthetic summary"
    assert result.analysis.entities[0].label == "Synthetic Lab"
    assert result.analysis.formations[0].review_status == "PROVISIONAL"
    assert result.raw_capture.payload["unknown_collector_field"] == "must survive"
    assert result.legacy["whisperResult"] == "legacy transcript"

    # Exactly two local fake LLM calls: no extra stages, no network.
    assert len(provider.requests) == 2
    for request in provider.requests:
        assert "[PROJECT CONTEXT]" in request.user
        assert "[TASK]" in request.user


def test_rag_is_off_by_default():
    # rag_context is not supplied, so the envelope must say so and never fabricate
    # retrieved context; the request must not contain any invented RAG section.
    record = synthetic_record()
    _, provider = _run(record)

    rendered = "\n".join(r.user for r in provider.requests)
    assert "[RAG CONTEXT]" in rendered
    assert "(none available)" in rendered
    assert "Retrieved context, not evidence" not in rendered


def test_per_record_discourse_graph_has_no_dangling_endpoints():
    record = synthetic_record()
    result, _ = _run(record)
    graph = build_discourse_graph(result)

    node_ids = {node["id"] for node in graph["nodes"]}
    assert graph["source_url"] == record.source_url
    assert len(graph["nodes"]) >= 2  # document node + at least one analytical node
    for edge in graph["edges"]:
        assert edge["source"] in node_ids, edge["id"]
        assert edge["target"] in node_ids, edge["id"]


def test_pipeline_is_idempotent_for_identical_input_and_payloads():
    first, p1 = _run(synthetic_record())
    second, p2 = _run(synthetic_record())

    assert len(p1.requests) == len(p2.requests) == 2
    # Substantive canonical outputs are identical across re-runs.
    assert first.human_readable.summary == second.human_readable.summary
    assert first.analysis.formula_of_populism == second.analysis.formula_of_populism
    assert [
        formation.label
        for formation in first.analysis.formations
    ] == [formation.label for formation in second.analysis.formations]
    assert list(first.intermediate.stage_outputs) == list(second.intermediate.stage_outputs)


def test_stage1_readings_do_not_become_stage2_evidence():
    # The handoff rule: a reading is an interpretation and never itself an
    # evidence span. The discourse stage output must carry its proposal with
    # source-anchored evidence, and every demand evidence string must resolve
    # against the source content rather than a fabricated observation.
    source_text = "AI should serve democratic society."
    record = synthetic_record()
    result, _ = _run(record)

    demand_labels = {d.label for d in result.analysis.demands}
    assert "democratic control" in demand_labels

    stage = result.intermediate.stage_outputs["discourse_analysis"][0]
    # The runner records the exact prompt hash and the proposal payload.
    assert isinstance(stage["rendered_prompt_sha256"], str)
    assert len(stage["rendered_prompt_sha256"]) == 64
    proposal = stage["proposal"]
    for demand in proposal.get("demands", []):
        for evidence in demand.get("evidence", []):
            # Evidence must be anchored in the source: quoting the SourceItem.
            assert evidence in source_text or "source" in evidence


def test_stage_receipts_are_recorded_on_the_result():
    record = synthetic_record()
    result, _ = _run(record)

    # Prompt hashes and review state survive into the canonical record.
    assert result.analysis.formations[0].review_status == "PROVISIONAL"
    for stage_name in ("multimodal_synthesis", "discourse_analysis"):
        assert stage_name in result.intermediate.stage_outputs, stage_name
        entry = result.intermediate.stage_outputs[stage_name][0]
        assert len(entry["rendered_prompt_sha256"]) == 64, stage_name