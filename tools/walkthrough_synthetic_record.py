#!/usr/bin/env python3
"""Runnable synthetic walkthrough of one record through the active analysis pipeline.

This is the executable twin of docs/ACTIVE_PIPELINE_WALKTHROUGH.md. From the
repository root run::

    .venv/bin/python tools/walkthrough_synthetic_record.py

The script builds one synthetic CanonicalRecord, answers the two model calls
with fixed fake proposals (never a real model), runs run_canonical_pipeline()
exactly as the worker does, and prints what the record looks like before and
after every transformation. The output is deterministic; the block marked
walkthrough-output in docs/ACTIVE_PIPELINE_WALKTHROUGH.md must equal it, and
tests/test_issue1001_synthetic_walkthrough.py enforces that.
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

SOURCE_URL = "https://example.invalid/synthetic/ai-debate-1"
QUOTE = "AI should serve democratic society."


class FakeProvider:
    """Answers each model call with a fixed proposal, in pipeline order."""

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


def synthetic_record() -> CanonicalRecord:
    """The one synthetic record the walkthrough follows."""
    return CanonicalRecord(
        source_url=SOURCE_URL,
        source={
            "platform": "synthetic",
            "author": "Researcher Example",
            "created_at": datetime(2026, 9, 16, 8, 0, tzinfo=UTC),
        },
        content={"title": "Synthetic AI debate", "text": QUOTE},
    )


def proposals() -> list:
    """The two fixed model answers: a descriptive summary, then a discourse proposal."""
    summary = MultimodalSummaryProposal(
        summary="Human-readable synthetic summary",
        narrative="A synthetic debate about democratic control of AI.",
        topics=["AI governance"],
        entities=["Synthetic Lab"],
    )
    discourse = DiscourseProposal(
        demands=[
            DiscursiveElement(label="democratic control", evidence=[QUOTE], confidence=0.8),
        ],
        nodal_point_candidates=[
            DiscursiveElement(label="AI", evidence=[QUOTE], confidence=0.7),
        ],
        formation_candidates=[
            DiscursiveElement(label="democratic AI project", evidence=[QUOTE], confidence=0.4),
        ],
        imaginary_candidates=[
            DiscursiveElement(label="democratically governed AI", evidence=[QUOTE], confidence=0.4),
        ],
        populist=False,
        non_populist_reason="No constitutive Us/Frontier pair is evidenced.",
        abstentions=["No empty signifier finding at document level."],
    )
    return [summary, discourse]


def run() -> CanonicalRecord:
    """Run the pipeline on the synthetic record and return the analysed record."""
    return run_canonical_pipeline(
        synthetic_record(),
        provider=FakeProvider(proposals()),
        context=PipelineContext(
            project_context="AI26 public methodological profile",
            source_context="Synthetic source codebook entry",
            situational_context="Latest daily summary",
            memory_context="Canonical signifier: AI",
            rag_context="Retrieved context, not evidence",
        ),
        model="fake-model",
        project_profile="ai26",
    )


def describe(record: CanonicalRecord) -> str:
    """Render the before/after report compared against the documented expected output."""
    analysis = record.analysis
    formations = ", ".join(
        f"{formation.label} ({formation.review_status})" for formation in analysis.formations
    )
    entities = ", ".join(entity.label for entity in analysis.entities)
    topics = ", ".join(t.label if hasattr(t, "label") else str(t) for t in analysis.topics)
    stage_keys = ", ".join(sorted(record.intermediate.stage_outputs))
    graph = record.intermediate.stage_outputs.get("discourse_graph") or {}
    nodes = graph.get("nodes", []) if isinstance(graph, dict) else []
    edges = graph.get("edges", []) if isinstance(graph, dict) else []
    lines = [
        "SYNTHETIC RECORD WALKTHROUGH",
        "",
        "BEFORE (the record Collection handed over)",
        f"  source_url            : {record.source_url}",
        "  source.platform       : synthetic",
        f"  content.text          : {record.content.text}",
        f"  content.text chars    : {len(record.content.text)}",
        "",
        "PIPELINE (run_canonical_pipeline, stage order)",
        "  preprocess -> summary -> discourse -> postprocess -> discourse_graph",
        "  model : fake-model (FakeProvider, no network call)",
        "",
        "AFTER (what the researcher can inspect)",
        f"  human_readable.summary : {record.human_readable.summary}",
        f"  analysis.topics        : {topics}",
        f"  analysis.entities      : {entities}",
        f"  analysis.formations    : {formations}",
        f"  analysis.populist      : {analysis.formula_of_populism.get('populist')}",
        f"  stage_outputs keys     : {stage_keys}",
        f"  discourse graph        : nodes={len(nodes)} edges={len(edges)}",
        f"  source_url unchanged   : {record.source_url == SOURCE_URL}",
    ]
    return "\n".join(lines)


def main() -> int:
    print(describe(run()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
