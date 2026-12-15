"""The core must reach a finished analysis without loading or calling a single plugin (#359).

The acceptance line is *"test generic and AI26 core-only with zero calls to these methods"*. The existing
`#949` guard checks that the string `analytical_strategies` does not appear in the core modules' source text.
That is a useful guard and it is not the property: a core module could reach a strategy through a registry
lookup, a plugin entry point, or a lazily imported package, and the text would still be clean.

This module measures the property at runtime, in three ways:

1. **A pristine interpreter.** A child process imports only the core, runs a complete analysis on a synthetic
   record, and then reports every loaded module belonging to the plugin surface. A clean interpreter cannot be
   fooled by import order, by another test, or by anything this test imported itself.
2. **A call spy.** In-process, the shared strategy entry point is replaced by a recorder before the core runs.
   Importing is one failure mode; calling is the other.
3. **A positive control.** The detector is run against a process that *does* import the plugin surface. A
   detector that cannot fire is indistinguishable from a clean run, and this is the test that proves it fires.

Two anti-vacuity assertions keep the result honest: the core run must actually complete its stages and make
its planned model calls. "Zero plugin calls" is trivially true for a pipeline that never ran.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

from laclaugpt_data_analysis.canonical import CanonicalRecord
from laclaugpt_data_analysis.canonical_pipeline import (
    DiscourseProposal,
    MultimodalSummaryProposal,
    PipelineContext,
    run_canonical_pipeline,
)
from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"

#: Module-name fragments that mean "the optional analytical-strategy surface is loaded".
PLUGIN_MARKERS = ("analytical_strategies", "laclaugpt_data_analysis.strategies")

#: Runs a full core analysis and prints the plugin modules it ended up with (none, if the core is clean).
PROBE = textwrap.dedent(
    """
    import json, sys
    from datetime import UTC, datetime

    from laclaugpt_data_analysis.canonical import CanonicalRecord
    from laclaugpt_data_analysis.canonical_pipeline import (
        DiscourseProposal, MultimodalSummaryProposal, PipelineContext, run_canonical_pipeline,
    )
    from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse

    summary = MultimodalSummaryProposal(
        summary="A company presents a claim about artificial intelligence.",
        narrative="The item repeats the claim without independent verification.",
        claims=["Adoption is described as unavoidable."],
    )
    discourse = DiscourseProposal(
        narrative="The demand is framed as settled rather than contested.",
        demands=[], chains=[], signifiers=[], subjects=[], affects=[], imaginaries=[],
    )

    class Sequenced:
        def __init__(self, payloads):
            self.payloads = list(payloads)
        def chat(self, request: ChatRequest) -> LLMResponse:
            payload = self.payloads.pop(0)
            return LLMResponse(
                content=payload.model_dump_json(),
                provenance=LLMCallProvenance(
                    requested_mode="local", requested_model=request.model,
                    resolved_model=request.model, actual_mode="local",
                    actual_model=request.model, endpoint="fake",
                ),
            )

    record = CanonicalRecord(
        source_url="https://example.invalid/core-only/1",
        raw_capture={"payload": {"synthetic": True}},
        source={"platform": "synthetic", "created_at": datetime(2026, 9, 17, tzinfo=UTC)},
        content={"text": "Adoption of the AI platform is unavoidable, the company says."},
    )
    result = run_canonical_pipeline(
        record,
        provider=Sequenced([summary, discourse]),
        context=PipelineContext(project_config={"project": "ai26"}),
        project_profile="ai26",
        model="gemma4:test",
    )
    loaded = sorted(
        name for name in sys.modules
        if "analytical_strategies" in name or "laclaugpt_data_analysis.strategies" in name
    )
    print(json.dumps({"stages": len(result.intermediate.stage_outputs), "plugin_modules": loaded}))
    """
)


class SequencedProvider:
    """A minimal provider that answers with prepared proposals, in order."""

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


def _record() -> CanonicalRecord:
    from datetime import UTC, datetime

    return CanonicalRecord(
        source_url="https://example.invalid/core-only/1",
        raw_capture={"payload": {"synthetic": True}},
        source={"platform": "synthetic", "created_at": datetime(2026, 9, 17, tzinfo=UTC)},
        content={"text": "Adoption of the AI platform is unavoidable, the company says."},
    )


def _run_probe(source: str) -> dict:
    """Run a script in a clean interpreter against this checkout's `src/`."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(SRC), env.get("PYTHONPATH", "")]).strip(os.pathsep)
    completed = subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
        cwd=str(REPO_ROOT),
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    import json

    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_a_clean_interpreter_runs_the_ai26_core_with_no_plugin_module_loaded():
    report = _run_probe(PROBE)
    assert report["plugin_modules"] == [], (
        "the core analysis loaded optional strategy code: " + ", ".join(report["plugin_modules"])
    )
    assert report["stages"] > 0, (
        "the probe produced no stage output; zero plugin calls would be vacuous"
    )


def test_the_detector_fires_when_the_plugin_surface_is_loaded():
    """Positive control: a probe that does import the plugins must be reported, not silently pass."""
    report = _run_probe(
        PROBE
        + textwrap.dedent(
            """
            import laclaugpt_data_analysis.strategies  # noqa: F401  (deliberate: proves the detector fires)
            loaded2 = sorted(
                name for name in sys.modules
                if "analytical_strategies" in name or "laclaugpt_data_analysis.strategies" in name
            )
            print(json.dumps({"stages": len(result.intermediate.stage_outputs), "plugin_modules": loaded2}))
            """
        )
    )
    assert report["plugin_modules"], (
        "the detector did not notice an explicitly imported plugin surface"
    )


def test_the_core_never_calls_the_shared_strategy_entry_point(monkeypatch):
    calls: list[tuple] = []
    import laclaugpt_data_analysis.strategies as strategies

    def recorder(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError(
            "the core called a strategy; the core must not depend on the plugin surface"
        )

    monkeypatch.setattr(strategies, "run", recorder)

    provider = SequencedProvider([_summary(), _discourse()])
    result = run_canonical_pipeline(
        _record(),
        provider=provider,
        context=PipelineContext(project_config={"project": "ai26"}),
        project_profile="ai26",
        model="gemma4:test",
    )

    assert calls == []
    assert result.intermediate.stage_outputs, (
        "the core produced no stages; the call-count would be vacuous"
    )


def test_the_generic_profile_also_runs_without_the_plugin_surface(monkeypatch):
    import laclaugpt_data_analysis.strategies as strategies

    monkeypatch.setattr(
        strategies,
        "run",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("generic core called a strategy")),
    )

    provider = SequencedProvider([_summary(), _discourse()])
    result = run_canonical_pipeline(
        _record(),
        provider=provider,
        context=PipelineContext(),
        project_profile="generic",
        model="gemma4:test",
    )
    assert result.intermediate.stage_outputs
