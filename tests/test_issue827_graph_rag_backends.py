"""GraphRAG first increment: local SQLite snapshots and an explicit SDK adapter (#827).

The tests use a synthetic AnalyticalGraph only. They prove the two new paths are opt-in, project
scoped, attributable and fail closed; they do not assert anything about a real corpus.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis.knowledge_graph import (
    AnalyticalGraph,
    GraphNode,
    GraphProvenance,
    SQLiteGraphStore,
)
from laclaugpt_data_analysis.strategies.graphrag import retrieve
from laclaugpt_data_analysis.strategies.settings import StrategySettings, StrategySettingsError


def _settings(tmp_path: Path, *, project_id: str = "ai26", **tools: object) -> StrategySettings:
    payload = {
        "strategy": "example",
        "enabled": True,
        "project_id": project_id,
        "provider": {"kind": "ollama_local", "model": "gemma4:12b"},
        "storage": {"backend": "sqlite", "sqlite_path": str(tmp_path / "strategies.sqlite3")},
        "tools": tools,
    }
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return StrategySettings.load(path, strategy="example")


def _graph(project_id: str = "ai26") -> AnalyticalGraph:
    return AnalyticalGraph(
        project_id=project_id,
        base_uri="https://example.invalid/graph/",
        nodes=[
            GraphNode(
                id="node:freedom",
                uri="https://example.invalid/graph/node/freedom",
                kind="signifier",
                layer="laclau",
                label="freedom",
                provenance=GraphProvenance(
                    source_id="src-1",
                    source_url="https://example.invalid/a",
                    method="synthetic",
                ),
                properties={"source_ids": ["https://example.invalid/a"]},
            )
        ],
    )


def test_sqlite_snapshot_is_read_through_the_existing_graph_contract(tmp_path: Path) -> None:
    graph_path = tmp_path / "graph.sqlite3"
    SQLiteGraphStore(graph_path).write(_graph())
    settings = _settings(
        tmp_path,
        graph_rag=True,
        graph_rag_backend="sqlite",
        graph_rag_sqlite_path=str(graph_path),
        graph_rag_top_k=3,
    )

    outcome = retrieve(settings, text="freedom and openness", title="Synthetic")

    assert outcome.context.status == "ok"
    assert outcome.context.mode == "graph-local"
    assert outcome.context.hits == ["https://example.invalid/a"]
    assert "[RAG source=" in outcome.rendered
    assert "freedom" in outcome.rendered


def test_sqlite_snapshot_is_project_scoped_and_fails_closed(tmp_path: Path) -> None:
    graph_path = tmp_path / "graph.sqlite3"
    SQLiteGraphStore(graph_path).write(_graph())
    settings = _settings(
        tmp_path,
        project_id="other",
        graph_rag=True,
        graph_rag_backend="sqlite",
        graph_rag_sqlite_path=str(graph_path),
    )

    outcome = retrieve(settings, text="freedom")

    assert outcome.context.status == "unavailable"
    assert outcome.context.hits == []
    assert outcome.context.detail == "KeyError"


def test_sdk_adapter_accepts_only_attributable_items(tmp_path: Path) -> None:
    class Session:
        def retrieve(self, query: str, *, top_k: int) -> list[dict[str, str]]:
            return [
                {"canonical_id": "https://example.invalid/a", "text": "freedom is articulated"},
                {"text": "ungrounded generated prose"},
            ]

    settings = _settings(
        tmp_path,
        graph_rag=True,
        graph_rag_backend="sdk",
        graph_rag_top_k=5,
    )

    outcome = retrieve(settings, text="freedom", sdk_session=Session())

    assert outcome.context.status == "ok"
    assert outcome.context.mode == "sdk"
    assert outcome.context.hits == ["https://example.invalid/a"]
    assert "ungrounded" not in outcome.rendered


def test_sdk_backend_without_a_session_is_unavailable_not_empty(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path,
        graph_rag=True,
        graph_rag_backend="sdk",
    )

    outcome = retrieve(settings, text="freedom")

    assert outcome.context.status == "unavailable"
    assert outcome.context.detail == "no SDK session supplied"


def test_graph_rag_is_still_disabled_by_default(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    outcome = retrieve(settings, text="freedom")

    assert outcome.context.status == "disabled"
    assert outcome.context.mode == "none"


def test_sqlite_backend_requires_a_snapshot_path(tmp_path: Path) -> None:
    with pytest.raises(StrategySettingsError, match="graph_rag_sqlite_path"):
        _settings(tmp_path, graph_rag=True, graph_rag_backend="sqlite")
