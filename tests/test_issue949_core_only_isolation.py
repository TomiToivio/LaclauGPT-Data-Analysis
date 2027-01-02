"""Core-only by default, extensions opt-in and isolated (#949, #380).

The owner directive is that Phase 0-2 are the whole default analysis, that every advanced
method is an explicitly selected extension, and that an extension's absence *or failure*
cannot block the core. Those three claims are testable mechanically, which is what this file
does -- the earlier audit described the structure; these tests pin the behaviour.

The strictest test here is the first one: its provider raises on any call it was not given a
payload for, so a single unnoticed extension call fails the test instead of quietly passing.
"""

from __future__ import annotations

from datetime import UTC, datetime

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    MultimodalSummaryProposal,
    PipelineContext,
)
from laclaugpt_data_analysis.contextual_pipeline import run_contextual_canonical_pipeline
from laclaugpt_data_analysis.critical_ai import CriticalAIAnalysis
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse


class StrictProvider:
    """Answers exactly the payloads it was given; any extra call is a test failure."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest) -> LLMResponse:
        self.requests.append(request)
        if not self.payloads:
            raise AssertionError(
                f"unexpected LLM call for a method that should not have run: {request.system[:120]!r}"
            )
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


class FailingProvider(StrictProvider):
    """Raises once the optional method's prompt is recognisable in the system message."""

    def __init__(self, payloads, marker: str):
        super().__init__(payloads)
        self.marker = marker

    def chat(self, request: ChatRequest) -> LLMResponse:
        if self.marker in request.system:
            self.requests.append(request)
            raise RuntimeError("synthetic extension failure")
        return super().chat(request)


def record(**overrides) -> CanonicalRecord:
    base = dict(
        source_url="https://example.invalid/issue-949/1",
        raw_capture={"payload": {"synthetic": True}},
        source={"platform": "synthetic", "created_at": datetime(2026, 12, 15, tzinfo=UTC)},
        content={
            "text": "AI policy actors debate whether open models should remain available.",
            "language": "en",
        },
    )
    base.update(overrides)
    return CanonicalRecord(**base)


def core_payloads():
    return [
        MultimodalSummaryProposal(summary="Synthetic AI policy source."),
        DiscourseProposal(populist=False, non_populist_reason="No populist relation evidenced."),
    ]


def context(analysis: dict | None = None) -> PipelineContext:
    return PipelineContext(
        config_revision="cfg-r1",
        codebook_revision="cb-r1",
        context_revision="ctx-r1",
        project_config_revision="project-r1",
        project_config={"analysis": analysis or {}},
    )


def run(item, provider, ctx, **kwargs):
    return run_contextual_canonical_pipeline(
        item,
        provider=provider,
        project_id="ai26",
        caller_context=ctx,
        project_profile="ai26",
        model="gemma4:test",
        **kwargs,
    )


def test_core_only_run_makes_exactly_the_two_core_calls():
    """No extension prompt is issued when nothing was selected.

    The provider raises on an unexpected call, so this asserts absence by behaviour rather
    than by reading configuration back.
    """
    provider = StrictProvider(core_payloads())

    result = run(record(), provider, context())

    assert len(provider.requests) == 2
    joined = " ".join(request.system for request in provider.requests)
    assert "Critical AI Studies" not in joined
    assert "Discourse Network Analysis" not in joined
    assert "critical_ai_analysis" not in result.intermediate.stage_outputs
    assert (
        "dna_statement_coding" not in result.ai26_stage_outputs
        if hasattr(result, "ai26_stage_outputs")
        else True
    )
    assert result.analysis.plugin_failures == {}


def test_selecting_one_extension_runs_only_that_extension():
    provider = StrictProvider([*core_payloads(), CriticalAIAnalysis(overall_summary="Synthetic.")])

    result = run(
        record(),
        provider,
        context({"critical_ai": {"enabled": True, "prompt_version": "v1"}}),
    )

    assert len(provider.requests) == 3
    assert "Critical AI Studies" in provider.requests[-1].system
    assert "Discourse Network Analysis" not in " ".join(r.system for r in provider.requests)
    assert "critical_ai_analysis" in result.intermediate.stage_outputs
    assert "dna_statement_coding" not in result.intermediate.stage_outputs


def test_a_failing_extension_cannot_block_the_core():
    """The acceptance criterion the earlier audit could not demonstrate.

    Before this guard the exception escaped the runner and the whole document failed because an
    optional method did. Now the core result survives and the failure is recorded.
    """
    provider = FailingProvider(core_payloads(), marker="Critical AI Studies")

    result = run(
        record(),
        provider,
        context({"critical_ai": {"enabled": True, "prompt_version": "v1"}}),
    )

    # The core still produced its analysis and its discourse graph.
    assert result.analysis.status == "analyzed"
    assert "discourse_graph" in result.intermediate.stage_outputs
    assert "critical_ai_analysis" not in result.intermediate.stage_outputs

    # The failure is recorded, not swallowed: a run that lost an extension is distinguishable
    # from one that never asked for it.
    failure = result.analysis.plugin_failures["critical_ai"]
    assert failure["error"] == "RuntimeError"
    assert failure["required"] is False
    # Only the class name is kept: an exception message can carry the analysed source span.
    assert "synthetic extension failure" not in repr(failure)


def test_a_failing_extension_does_not_lose_legacy_fields():
    legacy = {"country": "FI", "source_type": "synthetic", "custom_legacy_field": "kept"}
    item = record(legacy=dict(legacy))
    provider = FailingProvider(core_payloads(), marker="Critical AI Studies")

    result = run(
        item,
        provider,
        context({"critical_ai": {"enabled": True, "prompt_version": "v1"}}),
    )

    for key, value in legacy.items():
        assert result.legacy[key] == value, f"legacy field {key} was lost"


def test_the_core_is_identical_with_and_without_a_failing_extension():
    """Isolation means the core output does not depend on whether an extension ran."""
    clean = run(record(), StrictProvider(core_payloads()), context())
    broken = run(
        record(),
        FailingProvider(core_payloads(), marker="Critical AI Studies"),
        context({"critical_ai": {"enabled": True, "prompt_version": "v1"}}),
    )

    assert clean.analysis.status == broken.analysis.status
    assert clean.content.text == broken.content.text
    assert clean.analysis.plugin_failures == {}
    assert broken.analysis.plugin_failures["critical_ai"]["error"] == "RuntimeError"


def test_the_failure_record_is_serialisable():
    """The record has to survive persistence, or the isolation only exists in memory."""
    provider = FailingProvider(core_payloads(), marker="Critical AI Studies")
    result = run(
        record(),
        provider,
        context({"critical_ai": {"enabled": True, "prompt_version": "v1"}}),
    )

    dumped = result.model_dump(mode="json")
    assert dumped["analysis"]["plugin_failures"]["critical_ai"]["error"] == "RuntimeError"


def test_unavailable_dna_cannot_block_a_selected_sibling(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "laclaugpt_data_analysis.dna_statement_coding", None)
    provider = StrictProvider([*core_payloads(), CriticalAIAnalysis(overall_summary="Synthetic.")])
    result = run(
        record(),
        provider,
        context({"dna_statement_coding": {"enabled": True}, "critical_ai": {"enabled": True}}),
    )
    assert result.analysis.status == "analyzed"
    assert len(provider.requests) == 3
    assert result.analysis.plugin_failures == {
        "dna_statement_coding": {"error": "ModuleNotFoundError", "required": False}
    }
    assert result.intermediate.stage_outputs["critical_ai_analysis"][-1]["schema_version"]


def test_tags_and_truthy_text_do_not_select_plugins(monkeypatch):
    import sys

    for module in ("dna_statement_coding", "critical_ai"):
        monkeypatch.setitem(sys.modules, f"laclaugpt_data_analysis.{module}", None)
    provider = StrictProvider(core_payloads())
    ctx = context(
        {"dna_statement_coding": {"enabled": "false"}, "critical_ai": {"enabled": "true"}}
    )
    ctx.project_config["tags"] = ["critical_ai", "dna_statement_coding"]
    result = run(record(), provider, ctx)
    assert len(provider.requests) == 2
    assert result.analysis.plugin_failures == {}
    assert result.analysis.plugin_results == {}


def test_dna_failure_retains_the_original_failure_receipt():
    provider = FailingProvider(core_payloads(), marker="Discourse Network Analysis")
    result = run(record(), provider, context({"dna_statement_coding": {"enabled": True}}))
    failure = result.analysis.plugin_failures["dna_statement_coding"]
    assert failure["required"] is False
    assert failure["result_preserved"] is False
    assert failure["prompt_version"] == "v1"
    assert "critical_ai" not in result.analysis.plugin_failures
    assert result.analysis.status == "analyzed"
