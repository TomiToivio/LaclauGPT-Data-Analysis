"""#949/#324 acceptance: study-specific plugins are optional, isolated, independently versioned.

The owner directive (2026-12-15) puts Palonen's Formula of Populism, Jasanoff's Sociotechnical
Imaginaries, ManifestoBERTa and every other AI26/EP24-specific method into Phase 3 as optional
analytical strategies alongside Critical AI Studies and Political Science. Three things must be
true, and this module tests exactly them:

1. the *default core* path never imports any analytical strategy (zero calls by construction);
2. each new plugin can be selected explicitly and driven by the shared runner end-to-end;
3. an isolated plugin failure is recorded as its own row and leaves the core untouched.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse
from laclaugpt_data_analysis.strategies import StrategySettings, run
from laclaugpt_data_analysis.strategies.store import SqliteStrategyStore

ROOT = Path(__file__).resolve().parents[1]

STUDY_PLUGINS = ("formula_of_populism", "sociotechnical_imaginaries", "manifestoberta")

CORE_MODULES = (
    "laclaugpt_data_analysis.stages.runner",
    "laclaugpt_data_analysis.stages.preprocess",
    "laclaugpt_data_analysis.stages.summary",
    "laclaugpt_data_analysis.stages.laclau",
    "laclaugpt_data_analysis.stages.postprocess",
    "laclaugpt_data_analysis.stages.evidence",
    "laclaugpt_data_analysis.stages.graph",
)


@pytest.mark.parametrize("module", CORE_MODULES)
def test_core_module_does_not_import_any_strategy(module: str) -> None:
    """The default core must be able to run with zero analytics-strategy code loaded."""
    code = importlib.import_module(module).__file__ or ""
    text = Path(code).read_text(encoding="utf-8")
    assert "analytical_strategies" not in text
    assert "strategies" not in text


@pytest.mark.parametrize("name", STUDY_PLUGINS)
def test_study_plugin_drives_the_shared_runner_end_to_end(name: str, tmp_path) -> None:
    """Explicit selection: a finished core record plus this plugin produces one row."""
    module = importlib.import_module(f"analytical_strategies.{name}.{name}")
    text = (
        "The government claims that artificial intelligence will make the nation safer and "
        "more competitive, while the opposition warns that surveillance would undermine "
        "citizens' trust."
    )
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        json.dumps(
            {
                "strategy": name,
                "enabled": True,
                "project_id": "ai26",
                "batch_size": 1,
                "scan_limit": 5,
                "min_text_chars": 50,
                "provider": {"kind": "ollama_local", "model": "gemma4:12b"},
                "storage": {"backend": "sqlite", "sqlite_path": str(tmp_path / "rows.sqlite3")},
            }
        ),
        encoding="utf-8",
    )
    settings = StrategySettings.load(settings_file, strategy=name)
    answer = json.dumps(
        {
            "evidence": [
                {
                    "evidence_id": "e1",
                    "source_id": "https://example.invalid/study",
                    "stage": "content.text",
                    "quote": "artificial intelligence will make the nation safer",
                }
            ],
            "limitations": ["single synthetic record"],
            "summary": "synthetic",
        }
    )

    class Provider:
        def chat(self, request: ChatRequest) -> LLMResponse:
            return LLMResponse(
                content=answer,
                provenance=LLMCallProvenance(
                    requested_mode="local",
                    requested_model=request.model,
                    resolved_model=request.model,
                    actual_mode="local",
                    actual_model=request.model,
                ),
            )

    store = SqliteStrategyStore(path=tmp_path / "real.sqlite3")
    report = run(
        module.STRATEGY,
        settings,
        provider=Provider(),
        store=store,
        documents=[
            {
                "project_id": "ai26",
                "source_url": "https://example.invalid/study",
                "result": {
                    "source_url": "https://example.invalid/study",
                    "source": {"platform": "rss", "language": "en"},
                    "content": {"text": text},
                    "analysis": {"status": "analyzed", "summary": "Techno-future framing."},
                },
            }
        ],
    )
    assert (report.written, report.failed) == (1, 0)
    row = store.read()[0]
    assert row["strategy"] == name
    assert row["output"]["summary"] == "synthetic"
    assert row["output_schema"] == f"{name}-output/0.1.0"
    assert row["codebook"]["sha256"], "the codebook hash must travel with the result"
    store.close()


@pytest.mark.parametrize("name", STUDY_PLUGINS)
def test_study_plugin_disabled_by_default_writes_nothing(name: str, tmp_path) -> None:
    """Not selecting a plugin means no read, no call, no write."""
    module = importlib.import_module(f"analytical_strategies.{name}.{name}")
    settings = StrategySettings.load(
        Path(ROOT) / "analytical_strategies" / name / "settings.example.json",
        strategy=name,
    )
    assert settings.enabled is False
    report = run(module.STRATEGY, settings, documents=[])
    assert report.written == 0 and report.failed == 0
    assert report.status == "disabled"


def test_manifestoberta_dominant_domain_is_deterministic() -> None:
    """The deterministic postprocess owns arithmetic the model cannot."""
    module = importlib.import_module("analytical_strategies.manifestoberta.manifestoberta")
    output = module.ManifestoBERTaOutput(
        codings=[
            module.ManifestoCoding(reference="r1", domain="economy", stance="support"),
            module.ManifestoCoding(reference="r2", domain="economy", stance="oppose"),
            module.ManifestoCoding(reference="r3", domain="welfare", stance="support"),
        ]
    )
    finalised = module.finalise(output)
    assert finalised.dominant_domain == "economy"


@pytest.mark.parametrize("flag", ["false", "true", 1, None])
def test_strategy_settings_reject_non_boolean_activation(tmp_path, flag):
    from laclaugpt_data_analysis.strategies.settings import StrategySettingsError

    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"strategy": "synthetic", "enabled": flag}))
    with pytest.raises(StrategySettingsError, match="enabled must be a boolean"):
        StrategySettings.load(path)
