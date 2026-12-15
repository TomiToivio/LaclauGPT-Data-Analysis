"""Every optional strategy is a package with the same four artefacts and the same contract.

The point of this suite is uniformity: a new strategy is correct only if it declares itself like the
others, stays disabled by default, carries a codebook and a review notice, and can be driven by the
shared runner without strategy-specific glue. The scientific content of each prompt is a researcher's
decision; its *shape* is not.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis.strategies import StrategyOutput

ROOT = Path(__file__).resolve().parents[1] / "analytical_strategies"

STRATEGIES = (
    "analytical_strategy_example",
    "assemblage_theory",
    "controversy_mapping",
    "critical_ai_studies",
    "cyborg_anthropology",
    "discourse_network_analysis",
    "formula_of_populism",
    "graph_theory",
    "manifestoberta",
    "political_science",
    "sociotechnical_imaginaries",
)


def module_for(name: str):
    return importlib.import_module(f"analytical_strategies.{name}.{name}")


@pytest.mark.parametrize("name", STRATEGIES)
def test_each_strategy_ships_the_same_four_artefacts(name: str) -> None:
    directory = ROOT / name
    for filename in ("README.md", "settings.example.json", "codebook.json", f"{name}.py"):
        assert (directory / filename).is_file(), f"{name} is missing {filename}"


@pytest.mark.parametrize("name", STRATEGIES)
def test_example_settings_are_disabled_and_belong_to_their_own_strategy(name: str) -> None:
    payload = json.loads((ROOT / name / "settings.example.json").read_text(encoding="utf-8"))
    assert payload["strategy"] == name
    assert payload["enabled"] is False, "a shipped example must never be enabled"
    assert payload["project_id"], "an example must name an explicit project"
    assert payload["provider"]["kind"] in {"ollama_local", "ollama_cloud", "qwen_cloud"}
    assert payload["tools"]["graph_rag"] is False
    assert payload["storage"]["backend"] in {"mongo", "sqlite"}


@pytest.mark.parametrize("name", STRATEGIES)
def test_each_codebook_is_valid_json_with_entries(name: str) -> None:
    payload = json.loads((ROOT / name / "codebook.json").read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    assert payload.get("codebook") == name
    assert isinstance(payload.get("entries"), list)
    assert payload.get("status"), "a codebook must say how provisional it is"


@pytest.mark.parametrize("name", STRATEGIES)
def test_each_entry_point_declares_a_complete_definition(name: str) -> None:
    strategy = module_for(name).STRATEGY
    assert strategy.name == name
    assert strategy.version
    assert len(strategy.prompt) > 200, "a strategy prompt must state its method and its rules"
    assert issubclass(strategy.output_model, StrategyOutput)
    assert "verbatim" in strategy.prompt.casefold(), "every prompt must state the evidence rule"
    assert strategy.codebook_path.is_file()
    assert strategy.settings_path.is_file()


@pytest.mark.parametrize("name", STRATEGIES)
def test_each_readme_states_scope_limits_and_review(name: str) -> None:
    text = (ROOT / name / "README.md").read_text(encoding="utf-8")
    folded = text.casefold()
    for required in ("## theory", "## references", "## limitations", "## human validation"):
        assert required in folded, f"{name} README lacks {required}"
    assert "human-in-the-loop" in folded
    assert text.rstrip().endswith("LaclauGPT")
    assert "disabled by default" in folded


def test_a_real_strategy_drives_the_shared_runner_end_to_end(tmp_path) -> None:
    """The critical AI studies strategy, a fake model answer, and a SQLite round trip."""
    import json as _json

    from laclaugpt_data_analysis.llm.base import ChatRequest, LLMCallProvenance, LLMResponse
    from laclaugpt_data_analysis.strategies import StrategySettings, run

    module = module_for("critical_ai_studies")
    text = (
        "The ministry argues that artificial intelligence will secure national competitiveness, "
        "and that regulation must not slow down deployment."
    )
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        _json.dumps(
            {
                "strategy": "critical_ai_studies",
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
    settings = StrategySettings.load(settings_file, strategy="critical_ai_studies")
    answer = _json.dumps(
        {
            "evidence": [
                {
                    "evidence_id": "e1",
                    "source_id": "https://example.invalid/critical",
                    "stage": "content.text",
                    "quote": "secure national competitiveness",
                }
            ],
            "limitations": ["single synthetic record"],
            "codings": [
                {
                    "dimension": "political_economy",
                    "label": "productivity_and_growth_claim",
                    "description": "synthetic",
                    "evidence_ids": ["e1"],
                    "confidence": 0.4,
                    "uncertainty": "synthetic",
                }
            ],
            "silences": ["no account of who performs the work"],
            "positioned_actors": ["the ministry"],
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

    from laclaugpt_data_analysis.strategies.store import SqliteStrategyStore

    store = SqliteStrategyStore(path=tmp_path / "real.sqlite3")
    report = run(
        module.STRATEGY,
        settings,
        provider=Provider(),
        store=store,
        documents=[
            {
                "project_id": "ai26",
                "source_url": "https://example.invalid/critical",
                "result": {
                    "source_url": "https://example.invalid/critical",
                    "source": {"platform": "rss", "language": "en"},
                    "content": {"text": text},
                    "analysis": {"status": "analyzed", "summary": "Competitiveness framing."},
                },
            }
        ],
    )
    assert (report.written, report.failed) == (1, 0)
    row = store.read()[0]
    assert row["strategy"] == "critical_ai_studies"
    assert row["output"]["codings"][0]["dimension"] == "political_economy"
    assert row["codebook"]["sha256"], "the codebook hash must travel with the result"
    store.close()


def test_discourse_network_measures_are_computed_not_modelled() -> None:
    module = module_for("discourse_network_analysis")
    statements = [
        module.Statement(statement_id="s1", actor="a", concept="c", stance="support"),
        module.Statement(statement_id="s2", actor="b", concept="c", stance="support"),
        module.Statement(statement_id="s3", actor="c", concept="c", stance="oppose"),
    ]
    result = module.measures(statements)
    assert result["actors"] == {"a": 1, "b": 1, "c": 1}
    assert ["a", "b", "c", "support"] in result["agreement_pairs"]
    assert ["a", "c", "c"] in result["conflict_pairs"]
    assert result["computed"].startswith("deterministic")

    output = module.DiscourseNetworkOutput(statements=statements)
    finalised = module.finalise(output)
    assert finalised.actors == ["a", "b", "c"]
    assert finalised.measures["statements"] == 3


def test_graph_projection_rejects_a_dangling_edge() -> None:
    module = module_for("graph_theory")
    good = module.GraphTheoryOutput(
        nodes=[
            module.GraphNode(node_id="ministry", kind="institution", label="ministry"),
            module.GraphNode(node_id="competitiveness", kind="concept", label="competitiveness"),
        ],
        edges=[module.GraphEdge(source="ministry", relation="supports", target="competitiveness")],
    )
    projection = module.project(good)
    assert projection["nodes"] == 2 and projection["edges"] == 1
    assert projection["triples"][0][1] == "laclaugpt:supports"
    assert projection["isolated_nodes"] == []

    dangling = module.GraphTheoryOutput(
        nodes=[module.GraphNode(node_id="ministry", label="ministry")],
        edges=[module.GraphEdge(source="ministry", target="nowhere")],
    )
    with pytest.raises(module.GraphIntegrityError):
        module.project(dangling)
