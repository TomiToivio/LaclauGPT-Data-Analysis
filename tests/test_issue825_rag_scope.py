"""Graph RAG project isolation and the strategy/plugin combination matrix (#825).

The defect this file pins: ``GraphRAGRetriever`` wrote its filters into the audit and then searched the whole
graph, so a project-scoped call could return another project's nodes *while its own audit recorded a
restriction that had never been applied*. A wrong answer that documents itself as scoped is worse than an
obvious failure.

The four combinations at the end exist because "optional" has to mean the core still runs when neither the
strategy nor the retrieval plugin is installed.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from laclaugpt_data_analysis.knowledge_graph import (
    AnalyticalGraph,
    GraphNode,
    GraphProvenance,
)
from laclaugpt_data_analysis.stage3.config import Stage3Config
from laclaugpt_data_analysis.stage3.discourse_graphs import build_discourse_graph
from laclaugpt_data_analysis.stage3.rag.query import GraphRAGRetriever
from laclaugpt_data_analysis.stage3.rag.scope import node_matches, scope_status


def _node(node_id: str, kind: str, label: str, *, layer: str = "cross-layer") -> GraphNode:
    return GraphNode(
        id=node_id,
        uri=f"https://data.test/{node_id}",
        kind=kind,
        layer=layer,  # type: ignore[arg-type]
        label=label,
        provenance=GraphProvenance(
            source_id=f"src-{node_id}", source_url=f"https://example.test/{node_id}"
        ),
    )


def _graph(project: str = "ai26") -> AnalyticalGraph:
    return AnalyticalGraph(
        project_id=project,
        base_uri="https://data.test",
        nodes=[
            _node("n1", "demand", "AI investment"),
            _node("n2", "signifier", "AI investment risk"),
            _node("n3", "opponent", "AI investment"),
        ],
    )


def test_filters_are_actually_applied_not_only_audited() -> None:
    retriever = GraphRAGRetriever(_graph(), enabled=True, authorized_project_id="ai26")
    unfiltered = retriever.retrieve("investment", top_k=10)
    filtered = retriever.retrieve("investment", top_k=10, filters={"kind": "demand"})

    assert len(unfiltered.items) > len(filtered.items), "the filter must narrow the result"
    assert all(item.metadata["node_kind"] == "demand" for item in filtered.items)
    assert filtered.audit.filters == {"kind": "demand"}


def test_a_mismatched_project_returns_nothing_and_says_so() -> None:
    retriever = GraphRAGRetriever(_graph("ai26"), enabled=True, authorized_project_id="ep24")
    context = retriever.retrieve("investment")
    assert not context.items, "a refused scope must return no items"
    assert context.audit.status == "scope_mismatch"


def test_a_filtered_project_that_contradicts_the_graph_fails_closed() -> None:
    retriever = GraphRAGRetriever(_graph("ai26"), enabled=True, authorized_project_id="ai26")
    context = retriever.retrieve("investment", filters={"project_id": "ep24"})
    assert not context.items, "a refused scope must return no items"
    assert context.audit.status == "scope_mismatch"


def test_no_scope_is_a_refusal_not_a_wide_search() -> None:
    retriever = GraphRAGRetriever(_graph("ai26"), enabled=True)
    context = retriever.retrieve("investment")
    assert not context.items, "a refused scope must return no items"
    assert context.audit.status == "unscoped"


def test_disabled_beats_every_scope_rule() -> None:
    context = GraphRAGRetriever(_graph(), enabled=False, authorized_project_id="ai26").retrieve(
        "investment"
    )
    assert context.audit.status == "disabled"
    assert not context.items, "a refused scope must return no items"


def test_an_unknown_filter_key_cannot_widen_a_query() -> None:
    """A typo must exclude, never fall through to the whole graph."""
    node = _node("n1", "demand", "AI investment")
    assert node_matches(node, {"knd": "demand"}) is False
    assert node_matches(node, {"kind": "demand"}) is True


def test_a_node_without_the_filtered_field_is_excluded() -> None:
    node = _node("n1", "demand", "AI investment")
    node.snapshot_id = None
    assert node_matches(node, {"snapshot_id": "s1"}) is False


@pytest.mark.parametrize(
    ("requested", "graph", "filters", "expected"),
    [
        ("ai26", "ai26", {}, "ok"),
        ("AI26", "ai26", {}, "ok"),  # case is not a project boundary
        ("ep24", "ai26", {}, "scope_mismatch"),
        (None, "ai26", {"project_id": "ai26"}, "ok"),
        (None, "ai26", {}, "unscoped"),
        ("ai26", "ai26", {"project_id": "ep24"}, "scope_mismatch"),
    ],
)
def test_scope_status_matrix(requested, graph, filters, expected) -> None:
    assert (
        scope_status(requested_project=requested, graph_project=graph, filters=filters) == expected
    )


# --- the four combinations ---------------------------------------------------------------


def _record() -> dict:
    return {
        "source_url": "https://example.test/825/1",
        "analysis": {
            "claims": [{"id": "c1", "text": "Finland must invest in AI.", "evidence_ids": ["e1"]}]
        },
    }


def test_combination_neither_strategy_nor_retrieval() -> None:
    config = Stage3Config(project_id="ai26")
    assert config.discourse_graphs.enabled is False and config.rag.enabled is False


def test_combination_strategy_only() -> None:
    config = Stage3Config(project_id="ai26", discourse_graphs={"enabled": True, "export": "json"})
    graph = build_discourse_graph([_record()], project_id="ai26")
    assert graph.nodes, "strategy works without any retrieval"
    assert config.rag.enabled is False


def test_combination_retrieval_only() -> None:
    config = Stage3Config(project_id="ai26", rag={"enabled": True})
    retriever = GraphRAGRetriever(
        _graph(), enabled=config.rag.enabled, authorized_project_id="ai26"
    )
    assert retriever.retrieve("investment").items, "retrieval works without the strategy"
    assert config.discourse_graphs.enabled is False


def test_combination_both_enabled_stay_independent() -> None:
    config = Stage3Config(
        project_id="ai26",
        rag={"enabled": True},
        discourse_graphs={"enabled": True, "export": "json"},
    )
    graph = build_discourse_graph([_record()], project_id="ai26")
    retriever = GraphRAGRetriever(
        _graph(), enabled=config.rag.enabled, authorized_project_id="ai26"
    )
    assert graph.nodes and retriever.retrieve("investment").items
    # Retrieval does not require the strategy's vocabulary, and the strategy does not require retrieval.
    assert config.discourse_graphs.export == "json" and config.rag.enabled is True


def test_timestamp_is_recorded_on_every_retrieval() -> None:
    context = GraphRAGRetriever(_graph(), enabled=True, authorized_project_id="ai26").retrieve(
        "investment"
    )
    stamp = datetime.fromisoformat(context.audit.timestamp)
    assert stamp.tzinfo is not None and stamp <= datetime.now(UTC)


# --- vault import is a diff, never an apply ----------------------------------------------


def test_import_diff_proposes_and_never_applies(tmp_path) -> None:
    from laclaugpt_data_analysis.stage3.discourse_graphs import export_vault
    from laclaugpt_data_analysis.stage3.discourse_graphs.import_diff import diff_vault

    graph = build_discourse_graph([_record()], project_id="ai26")
    export_vault(graph, tmp_path / "vault")

    file = next(
        p for p in (tmp_path / "vault").iterdir() if p.name.startswith("AttributedUtterance")
    )
    file.write_text(
        file.read_text(encoding="utf-8").replace(
            "Finland must invest in AI.", "Finland must not invest in AI."
        ),
        encoding="utf-8",
    )

    result = diff_vault(graph, tmp_path / "vault")
    assert result.applied is False
    assert len(result.changes) == 1
    change = result.changes[0]
    assert change.requires_review is True and change.field == "text"
    assert "not invest" in change.found
    # the graph itself is untouched: a vault edit cannot mutate the projection
    assert graph.nodes[0].text == "Finland must invest in AI."
    assert not hasattr(diff_vault, "apply")


def test_import_diff_reports_a_missing_node_rather_than_inventing_one(tmp_path) -> None:
    from laclaugpt_data_analysis.stage3.discourse_graphs.import_diff import diff_vault

    graph = build_discourse_graph([_record()], project_id="ai26")
    result = diff_vault(graph, tmp_path / "absent")
    assert result.changes == []
    assert result.unreadable, "a missing vault is reported, not treated as an empty one"
