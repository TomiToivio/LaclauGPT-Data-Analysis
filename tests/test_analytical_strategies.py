"""The optional-strategy machinery: envelope, isolation, evidence, idempotency, failure handling.

These tests use synthetic records and a fake provider on purpose. The scientific question a strategy
asks is the researcher's; what has to be proven here is that the machinery cannot corrupt the corpus,
cannot pass an unverified quotation off as evidence, and cannot let one bad record take a run down.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import Field

from laclaugpt_data_analysis.llm.base import (
    ChatRequest,
    LLMCallProvenance,
    LLMResponse,
    TransientProviderError,
)
from laclaugpt_data_analysis.strategies import (
    EvidenceError,
    EvidenceLink,
    StrategyDefinition,
    StrategyOutput,
    StrategySettings,
    StrategySettingsError,
    run,
    validate_evidence,
)
from laclaugpt_data_analysis.strategies.providers import build_provider
from laclaugpt_data_analysis.strategies.settings import ProviderSettings
from laclaugpt_data_analysis.strategies.sources import build_input, eligible, read_from_jsonl
from laclaugpt_data_analysis.strategies.store import SqliteStrategyStore, export_csv

TEXT = (
    "A synthetic council hearing about a data centre. The developer calls the project energy "
    "independence and displays a grid map. A resident asks who pays for the new connection."
)
SUMMARY = "The hearing stages independence against cost."


class ExampleOutput(StrategyOutput):
    """A stand-in for a real strategy's typed output."""

    claims: list[str] = Field(default_factory=list)


def record(
    source_url: str = "https://example.invalid/a", *, text: str = TEXT, status: str = "analyzed"
) -> dict:
    return {
        "project_id": "ai26",
        "source_url": source_url,
        "result": {
            "source_url": source_url,
            "source": {"platform": "rss", "language": "en"},
            "content": {"text": text, "title": "Synthetic hearing"},
            "analysis": {"status": status, "summary": SUMMARY},
        },
    }


def settings(tmp_path: Path, **overrides: Any) -> StrategySettings:
    payload = {
        "strategy": "example",
        "enabled": True,
        "project_id": "ai26",
        "batch_size": 5,
        "scan_limit": 10,
        "max_attempts": 2,
        "min_text_chars": 50,
        "provider": {"kind": "ollama_local", "model": "gemma4:12b"},
        "storage": {"backend": "sqlite", "sqlite_path": str(tmp_path / "strategies.sqlite3")},
    }
    payload.update(overrides)
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return StrategySettings.load(path, strategy="example")


def definition(
    tmp_path: Path, *, output_model: type[StrategyOutput] = ExampleOutput
) -> StrategyDefinition:
    codebook = tmp_path / "codebook.json"
    codebook.write_text(json.dumps({"entries": [{"label": "independence"}]}), encoding="utf-8")
    return StrategyDefinition(
        name="example",
        version="0.1.0",
        title="Example strategy",
        prompt="You are a synthetic research instrument used only by tests.",
        output_model=output_model,
        settings_path=tmp_path / "settings.json",
        codebook_path=codebook,
    )


def answer(quote: str = "energy independence", *, source: str = "https://example.invalid/a") -> str:
    return json.dumps(
        {
            "evidence": [
                {
                    "evidence_id": "e1",
                    "source_id": source,
                    "stage": "content.text",
                    "quote": quote,
                }
            ],
            "limitations": ["synthetic"],
            "claims": ["synthetic claim"],
        }
    )


class FakeProvider:
    """A provider that answers with fixed content and counts its calls."""

    def __init__(self, content: str = "", *, failures: int = 0) -> None:
        self.content = content
        self.failures = failures
        self.calls = 0

    def chat(self, request: ChatRequest) -> LLMResponse:
        self.calls += 1
        if self.calls <= self.failures:
            raise TransientProviderError("synthetic transient failure")
        return LLMResponse(
            content=self.content,
            provenance=LLMCallProvenance(
                requested_mode="local",
                requested_model=request.model,
                resolved_model=request.model,
                actual_mode="local",
                actual_model=request.model,
                endpoint="http://127.0.0.1:11434",
                attempts=1,
            ),
        )


def test_a_disabled_strategy_reads_nothing_and_writes_nothing(tmp_path: Path) -> None:
    config = settings(tmp_path, enabled=False)
    store = SqliteStrategyStore(path=tmp_path / "unused.sqlite3")
    report = run(definition(tmp_path), config, provider=FakeProvider("{}"), store=store)
    assert report.status == "disabled"
    assert report.scanned == 0
    assert store.read() == []
    store.close()


def test_an_enabled_run_needs_a_project_scope(tmp_path: Path) -> None:
    with pytest.raises(StrategySettingsError):
        settings(tmp_path, project_id="")


def test_settings_refuse_unknown_keys_and_other_strategies_names(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "strategy": "example",
                "enabled": False,
                "provider": {"kind": "ollama_local", "model": "x", "temperature": 1},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(StrategySettingsError):
        StrategySettings.load(path)
    path.write_text(json.dumps({"strategy": "other", "enabled": False}), encoding="utf-8")
    with pytest.raises(StrategySettingsError):
        StrategySettings.load(path, strategy="example")


def test_core_eligibility_requires_a_finished_status_and_text() -> None:
    assert eligible(record(), statuses=("analyzed",))
    assert not eligible(record(status=""), statuses=("analyzed",))
    empty = record()
    empty["result"]["content"]["text"] = "   "
    assert not eligible(empty, statuses=("analyzed",))


def test_build_input_is_deterministic_and_bounded() -> None:
    first = build_input(record(), project_id="ai26", max_input_chars=10_000)
    second = build_input(record(), project_id="ai26", max_input_chars=10_000)
    assert first is not None and second is not None
    assert first.input_digest == second.input_digest
    assert "energy independence" in first.render()
    assert SUMMARY in first.render()

    cut = build_input(record(), project_id="ai26", max_input_chars=20)
    assert cut is not None and cut.truncated
    assert "truncated" in cut.render()


def test_evidence_must_be_a_verbatim_span_of_the_shown_text() -> None:
    item = build_input(record(), project_id="ai26")
    assert item is not None
    good = EvidenceLink(
        evidence_id="e1",
        source_id=item.source_id,
        stage="content.text",
        quote="energy independence",
    )
    validate_evidence([good], source_id=item.source_id, stages=item.stages)
    paraphrased = EvidenceLink(
        evidence_id="e2", source_id=item.source_id, stage="content.text", quote="power sovereignty"
    )
    with pytest.raises(EvidenceError):
        validate_evidence([paraphrased], source_id=item.source_id, stages=item.stages)
    other_record = EvidenceLink(
        evidence_id="e3",
        source_id="https://example.invalid/b",
        stage="content.text",
        quote="energy independence",
    )
    with pytest.raises(EvidenceError):
        validate_evidence([other_record], source_id=item.source_id, stages=item.stages)


def test_a_synthetic_round_trip_writes_one_provisional_envelope(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "roundtrip.sqlite3")
    report = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    assert report.status == "ok"
    assert (report.written, report.duplicates, report.failed) == (1, 0, 0)
    stored = store.read()
    store.close()
    assert len(stored) == 1
    envelope = stored[0]
    assert envelope["project_id"] == "ai26"
    assert envelope["strategy"] == "example"
    assert envelope["status"] == "provisional"
    assert envelope["review"]["status"] == "PROVISIONAL"
    assert envelope["output"]["claims"] == ["synthetic claim"]
    assert envelope["model"]["actual_model"] == "gemma4:12b"
    assert envelope["prompt"]["sha256"]
    assert envelope["input_digest"]


def test_the_same_inputs_are_the_same_result_and_are_not_stored_twice(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "idempotent.sqlite3")
    first = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    second = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    assert (first.written, first.duplicates) == (1, 0)
    assert (second.written, second.duplicates) == (0, 1)
    assert len(store.read()) == 1
    store.close()


def test_a_changed_prompt_is_a_new_result(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "prompt-change.sqlite3")
    run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    changed = StrategyDefinition(
        **{
            **definition(tmp_path).__dict__,
            "prompt": "A different synthetic instrument.",
        }
    )
    report = run(
        changed, config, provider=FakeProvider(answer()), store=store, documents=[record()]
    )
    assert report.written == 1
    assert len(store.read()) == 2
    store.close()


def test_an_unverified_citation_fails_that_record_only(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "evidence.sqlite3")
    documents = [record("https://example.invalid/bad"), record("https://example.invalid/good")]
    report = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer(quote="a quotation nobody said")),
        store=store,
        documents=documents,
    )
    assert report.failed == 2  # the fake provider repeats the bad quotation
    assert {failure["error"] for failure in report.failures} == {"EvidenceError"}
    stored = store.read()
    assert [row["status"] for row in stored] == ["failed", "failed"]
    assert all(row["output"] == {} for row in stored)
    store.close()


def test_a_transient_provider_failure_is_retried_then_recorded(tmp_path: Path) -> None:
    config = settings(tmp_path, max_attempts=2)
    store = SqliteStrategyStore(path=tmp_path / "retry.sqlite3")
    recovered = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer(), failures=1),
        store=store,
        documents=[record()],
    )
    assert recovered.written == 1 and recovered.failed == 0
    exhausted = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer(), failures=5),
        store=store,
        documents=[record("https://example.invalid/exhausted")],
    )
    assert exhausted.failed == 1
    assert exhausted.failures[0]["error"] == "TransientProviderError"
    store.close()


def test_one_record_failing_does_not_stop_the_batch(tmp_path: Path) -> None:
    class FlakyProvider(FakeProvider):
        def chat(self, request: ChatRequest) -> LLMResponse:
            if "example.invalid/bad" in request.user:
                raise RuntimeError("synthetic provider bug")
            return super().chat(request)

    config = settings(tmp_path, max_attempts=1)
    store = SqliteStrategyStore(path=tmp_path / "batch.sqlite3")
    report = run(
        definition(tmp_path),
        config,
        provider=FlakyProvider(answer(source="https://example.invalid/good")),
        store=store,
        documents=[record("https://example.invalid/bad"), record("https://example.invalid/good")],
    )
    assert (report.processed, report.written, report.failed) == (2, 2, 1)
    statuses = sorted(row["status"] for row in store.read())
    assert statuses == ["failed", "provisional"]
    store.close()


def test_graph_rag_is_recorded_as_disabled_by_default(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "graph.sqlite3")
    run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    assert store.read()[0]["graph_context"]["status"] == "disabled"
    store.close()


def test_a_required_graph_tool_that_does_not_answer_fails_loudly(
    tmp_path: Path, monkeypatch
) -> None:
    from laclaugpt_data_analysis.strategies import runner
    from laclaugpt_data_analysis.strategies.contract import GraphContext
    from laclaugpt_data_analysis.strategies.graphrag import RetrievalOutcome

    monkeypatch.setattr(
        runner,
        "retrieve",
        lambda *args, **kwargs: RetrievalOutcome(
            context=GraphContext(status="unavailable", mode="hybrid", detail="ConnectionError")
        ),
    )
    config = settings(
        tmp_path,
        tools={"graph_rag": True, "graph_rag_required": True, "graph_rag_mode": "hybrid"},
    )
    store = SqliteStrategyStore(path=tmp_path / "graph-required.sqlite3")
    report = run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    assert report.failed == 1
    assert report.failures[0]["error"] == "StrategyRunError"
    store.close()


def test_provider_selection_refuses_unknown_kinds_and_missing_qwen_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(StrategySettingsError):
        build_provider(ProviderSettings(kind="not_a_provider", model="x"))
    monkeypatch.delenv("LACLAUGPT_QWENCLOUD_API_KEY", raising=False)
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    provider = build_provider(ProviderSettings(kind="qwen_cloud", model="qwen3.8-flash"))
    with pytest.raises(StrategySettingsError):
        provider.chat(ChatRequest(model="qwen3.8-flash", system="s", user="u"))


def test_csv_export_keeps_the_structured_output_verbatim(tmp_path: Path) -> None:
    config = settings(tmp_path)
    store = SqliteStrategyStore(path=tmp_path / "export.sqlite3")
    run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=store,
        documents=[record()],
    )
    target = tmp_path / "results.csv"
    written = export_csv(target, store.read())
    store.close()
    assert written == 1
    header = target.read_text(encoding="utf-8").splitlines()[0]
    assert "output_json" in header and "prompt_sha256" in header


def test_the_jsonl_profile_reads_local_records(tmp_path: Path) -> None:
    path = tmp_path / "records.jsonl"
    path.write_text(
        json.dumps(record()) + "\n\n" + json.dumps(record("https://example.invalid/b")) + "\n",
        encoding="utf-8",
    )
    documents = read_from_jsonl(path)
    assert len(documents) == 2


def test_restore_moves_envelopes_between_stores_without_overwriting(tmp_path: Path) -> None:
    from laclaugpt_data_analysis.strategies.restore import read_sqlite, restore
    from laclaugpt_data_analysis.strategies.store import SqliteStrategyStore

    config = settings(tmp_path)
    source = SqliteStrategyStore(path=tmp_path / "source.sqlite3")
    run(
        definition(tmp_path),
        config,
        provider=FakeProvider(answer()),
        store=source,
        documents=[record()],
    )
    source.close()
    documents = read_sqlite(tmp_path / "source.sqlite3")
    assert len(documents) == 1

    target = SqliteStrategyStore(path=tmp_path / "target.sqlite3")
    assert restore(documents, target) == (1, 0)
    # A second restore is a duplicate, not a rewrite: the idempotency key travels with the envelope.
    assert restore(documents, target) == (0, 1)
    assert target.read()[0]["output"]["claims"] == ["synthetic claim"]
    target.close()


def test_restore_rejects_a_document_that_is_not_a_strategy_result(tmp_path: Path) -> None:
    from laclaugpt_data_analysis.strategies.restore import RestoreError, restore
    from laclaugpt_data_analysis.strategies.store import SqliteStrategyStore

    target = SqliteStrategyStore(path=tmp_path / "broken.sqlite3")
    with pytest.raises(RestoreError):
        restore([{"source_id": "x"}], target)
    assert target.read() == []
    target.close()


def test_the_core_pipeline_does_not_import_the_optional_strategies() -> None:
    """An optional extension that a core import drags in is no longer optional."""
    import os
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    code = (
        "import sys; "
        "import laclaugpt_data_analysis.canonical; "
        "import laclaugpt_data_analysis.pipelines.registry; "
        "print('laclaugpt_data_analysis.strategies' in sys.modules)"
    )
    environment = {**os.environ, "PYTHONPATH": f"{root / 'src'}{os.pathsep}{root}"}
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=180, env=environment
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"
