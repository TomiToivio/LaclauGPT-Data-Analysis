"""Discourse Graphs analytical strategy: layers, non-equivalences, isolation (#259)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from laclaugpt_data_analysis.stage3.config import Stage3Config
from laclaugpt_data_analysis.stage3.discourse_graphs import (
    DiscourseGraphNode,
    build_discourse_graph,
    export_vault,
)
from laclaugpt_data_analysis.stage3.discourse_graphs.schema import DiscourseGraphEdge


def _record(**analysis_extra) -> dict:
    analysis = {
        "claims": [
            {
                "id": "c1",
                "text": "Finland must invest in AI to stay competitive.",
                "review_state": "unreviewed",
                "evidence_ids": ["e1"],
            }
        ],
        **analysis_extra,
    }
    return {"source_url": "https://example.test/259/1", "analysis": analysis}


def test_disabled_by_default() -> None:
    config = Stage3Config(project_id="ai26")
    assert config.discourse_graphs.enabled is False
    assert config.discourse_graphs.export == "none"
    assert config.discourse_graphs.require_reviewed_claims is True


def test_a_politicians_assertion_is_an_attributed_utterance_not_a_research_claim() -> None:
    graph = build_discourse_graph([_record()], project_id="ai26", run_id="r1")
    assert len(graph.nodes) == 1
    node = graph.nodes[0]
    assert node.kind == "AttributedUtterance"
    assert node.layer == "empirical"


def test_only_human_reviewed_research_claims_enter_the_synthesis_layer() -> None:
    record = _record()
    record["analysis"]["claims"][0].update(
        {"review_state": "human_reviewed", "claim_kind": "research_claim"}
    )
    graph = build_discourse_graph([record], project_id="ai26")
    node = graph.nodes[0]
    assert node.kind == "ResearchClaim" and node.layer == "synthesis"


def test_equivalence_is_never_exported_as_support() -> None:
    """The mapping this module exists to refuse."""
    record = _record(
        relations=[{"kind": "equivalence", "source": "c1", "target": "c2"}],
        evidential_support=[{"from": "c1", "to": "c9", "evidence_ids": ["e2"]}],
    )
    graph = build_discourse_graph([record], project_id="ai26")
    relations = {edge.relation for edge in graph.edges}
    assert "supports" in relations  # the explicit evidential field still exports
    assert any(
        "equivalence" in item and "constitutive political relation" in item
        for item in graph.unmapped
    )
    # and the equivalence itself produced no edge
    assert not any(
        edge.relation in {"supports", "opposes"} and edge.source == "c1" and edge.target == "c2"
        for edge in graph.edges
    )


def test_nodes_without_evidence_are_reported_not_created() -> None:
    record = _record()
    record["analysis"]["claims"][0].pop("evidence_ids")
    graph = build_discourse_graph([record], project_id="ai26")
    assert graph.nodes == ()
    assert any("no evidence_ids" in item for item in graph.unmapped)


def test_layers_cannot_be_mixed_in_a_node() -> None:
    with pytest.raises(ValidationError, match="layer"):
        DiscourseGraphNode(id="n1", kind="ResearchQuestion", layer="empirical", project_id="ai26")


def test_ep24_cannot_export_a_vault_or_exchange_file() -> None:
    for export in ("obsidian", "json"):
        with pytest.raises(ValidationError, match="EP24"):
            Stage3Config(
                project_id="ep24",
                discourse_graphs={"enabled": True, "export": export, "vault_path": "/tmp/vault"},
            )


def test_vault_export_writes_nodes_relations_and_a_manifest(tmp_path: Path) -> None:
    record = _record(
        plugin_results={
            "discourse_graphs": {
                "questions": [
                    {
                        "id": "q1",
                        "text": "How do Finnish actors articulate AI?",
                        "evidence_ids": ["e0"],
                    }
                ]
            }
        },
    )
    graph = build_discourse_graph([record], project_id="ai26", run_id="r1")
    manifest = export_vault(graph, tmp_path / "vault")
    assert manifest["nodes"] == len(graph.nodes)
    files = sorted(p.name for p in (tmp_path / "vault").iterdir())
    assert "index.md" in files
    text = (tmp_path / "vault" / "index.md").read_text(encoding="utf-8")
    assert "generated_by: LaclauGPT" in text


def test_export_is_deterministic() -> None:
    record = _record()
    first = build_discourse_graph([record], project_id="ai26", run_id="r1").model_dump(mode="json")
    second = build_discourse_graph([record], project_id="ai26", run_id="r1").model_dump(mode="json")
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_evidential_edge_requires_a_real_relation_kind() -> None:
    with pytest.raises(ValidationError):
        DiscourseGraphEdge(
            source="a", target="b", relation="equivalent_to", layer="synthesis", project_id="ai26"
        )
