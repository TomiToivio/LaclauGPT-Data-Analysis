"""Follow an invented statement from source text to a candidate demand and graph.

The two scripted replies make this reproducible offline. They illustrate coding
decisions, not a model's ability to infer the speaker's political position.
"""

from datetime import UTC, datetime

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse
from laclaugpt_data_analysis.stages.proposals import (
    DiscourseProposal,
    DiscursiveElement,
    MultimodalSummaryProposal,
)
from laclaugpt_data_analysis.stages.runner import run_canonical_pipeline

STATEMENT = "Residents should vote on AI projects."


class ScriptedReader:
    """Supply a description first and an interpretation second."""

    def __init__(self) -> None:
        self.replies = iter(
            [
                MultimodalSummaryProposal(summary="Residents ask for a vote."),
                DiscourseProposal(
                    demands=[DiscursiveElement(label="public vote", evidence=[STATEMENT])]
                ),
            ]
        )

    def chat(self, request: ChatRequest) -> LLMResponse:
        """Return the next fixed answer without contacting a model."""
        return LLMResponse(
            content=next(self.replies).model_dump_json(),
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model=request.model,
                resolved_model="scripted",
                actual_mode="local",
                actual_model="scripted",
            ),
        )


def analyze_example(text: str = STATEMENT) -> CanonicalRecord:
    """Run the canonical pipeline with a fixed date and no external services."""
    record = CanonicalRecord(
        source_url="https://example.invalid/vote",
        source={"platform": "synthetic", "created_at": datetime(2025, 1, 1, tzinfo=UTC)},
        content={"text": text},
    )
    return run_canonical_pipeline(
        record, provider=ScriptedReader(), require_resolving_evidence=True
    )


def main() -> None:
    """Print the source, proposed interpretation and evidence trail."""
    record = analyze_example()
    stages = record.intermediate.stage_outputs
    print("Source:", record.content.text)
    print("Summary:", record.analysis.summary)
    print("Candidate demand:", record.analysis.demands[0].label)
    print("Evidence:", record.analysis.demands[0].evidence_ids[0])
    graph = stages["discourse_graph"][-1]
    print("Evidence link:", graph["edges"][0]["type"], graph["edges"][0]["target"])


if __name__ == "__main__":
    main()
