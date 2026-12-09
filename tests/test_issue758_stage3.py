"""Stage 3 knot, graph, normalization, export and isolation tests (#758)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from laclaugpt_data_analysis.stage3.assemblage.build import build_assemblage_graph
from laclaugpt_data_analysis.stage3.cli import main
from laclaugpt_data_analysis.stage3.config import (
    GraphExportConfig,
    KnotConfig,
    Stage3Config,
    load_config,
)
from laclaugpt_data_analysis.stage3.export.falkordb import (
    FalkorDBUnavailable,
)
from laclaugpt_data_analysis.stage3.export.falkordb import (
    export_graph as export_falkordb,
)
from laclaugpt_data_analysis.stage3.export.portable import export_graph
from laclaugpt_data_analysis.stage3.knot.from_analyses import build_knot
from laclaugpt_data_analysis.stage3.knot.llm import KnotPromptPending, enrich_knot
from laclaugpt_data_analysis.stage3.knot.schema import KnotAnalysis, KnotComponent, KnotRelation
from laclaugpt_data_analysis.stage3.normalize import normalize_snapshot
from laclaugpt_data_analysis.stage3.pipeline import run
from laclaugpt_data_analysis.stage3.rag.query import GraphRAGRetriever
from laclaugpt_data_analysis.stage3.snapshot import SnapshotError, load_snapshot, write_manifest

ROOT = Path(__file__).resolve().parents[1]


def _record() -> dict:
    return {
        "source_url": "https://example.test/stage3/1",
        "source": {"platform": "x", "language": "en", "country": "FI"},
        "content": {"text": "AI policy"},
        "analysis": {
            "status": "analysis-complete",
            "entities": [
                {
                    "entity_id": "alice",
                    "label": "Alice Example",
                    "entity_type": "person",
                    "evidence_ids": ["e1"],
                },
                {
                    "entity_id": "acme",
                    "label": "ACME",
                    "entity_type": "organization",
                    "evidence_ids": ["e2"],
                },
            ],
            "signifiers": [
                {"object_id": "ai", "label": "AI", "kind": "signifier", "evidence_ids": ["e3"]}
            ],
            "relations": [
                {
                    "relation_id": "r1",
                    "relation_type": "articulates",
                    "source_ref": "alice",
                    "target_ref": "ai",
                    "evidence_ids": ["e4"],
                }
            ],
            "assemblages": [
                {
                    "assemblage_id": "assembly-1",
                    "label": "AI lobby",
                    "component_ids": ["alice", "acme", "ai"],
                    "evidence_ids": ["e1", "e2", "e3"],
                    "valid_from": "2026-01-01T00:00:00+00:00",
                    "valid_to": "2026-03-01T00:00:00+00:00",
                },
                {
                    "assemblage_id": "assembly-2",
                    "label": "AI protest",
                    "component_ids": ["alice", "ai"],
                    "overlaps_with": ["assembly-1"],
                    "evidence_ids": ["e1", "e3"],
                    "valid_from": "2026-02-01T00:00:00+00:00",
                },
            ],
        },
    }


def _write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )
    return path


def test_stage3_is_disabled_and_ep24_cannot_export_public_graphs() -> None:
    config = Stage3Config(project_id="ai26")
    assert config.enabled is False
    assert config.knot.enabled is False
    assert config.rag.enabled is False
    assert config.graph.export == "none"

    with pytest.raises(ValidationError, match="EP24"):
        Stage3Config(
            project_id="ep24",
            enabled=True,
            graph={"export": "falkordb", "falkordb": {"enabled": True}},
        )
    with pytest.raises(ValidationError, match="EP24"):
        Stage3Config(project_id="ep24", enabled=True, rag={"enabled": True})


def test_example_config_is_disabled_and_loads() -> None:
    config = load_config(ROOT / "analytical_strategies/configs/ai26.example.yaml")
    assert config.enabled is False
    assert config.knot.enabled is False
    assert config.graph.export == "json"
    assert config.rag.enabled is False


def test_snapshot_is_immutable_and_run_binding_is_checked(tmp_path: Path) -> None:
    path = _write_jsonl(tmp_path / "records.jsonl", [_record()])
    snapshot = load_snapshot(path, project_id="ai26")
    assert snapshot.record_count == 1
    assert snapshot.digest.startswith("sha256:")
    assert snapshot.records[0]["source_url"] == "https://example.test/stage3/1"

    manifest = write_manifest(snapshot, tmp_path / "out", run_id="run-1")
    assert manifest.is_file()
    write_manifest(snapshot, tmp_path / "out", run_id="run-1")

    changed = _record()
    changed["content"]["text"] = "changed"
    _write_jsonl(path, [changed])
    changed_snapshot = load_snapshot(path, project_id="ai26")
    with pytest.raises(SnapshotError, match="digest"):
        write_manifest(changed_snapshot, tmp_path / "out", run_id="run-1")


def test_knot_is_conservative_and_keeps_overlapping_assemblages() -> None:
    knot = build_knot([_record()], project_id="ai26")
    assert {component.kind for component in knot.components} == {"human", "collective", "signifier"}
    assert len(knot.relations) == 1
    assert len(knot.assemblages) == 2
    assert knot.assemblages[1].overlaps_with == ["assembly-1"]
    assert any("no LLM" in limitation for limitation in knot.limitations)


def test_llm_knot_enrichment_is_blocked() -> None:
    with pytest.raises(KnotPromptPending, match="prompt handoff"):
        enrich_knot({}, provider=object())


def test_knot_reads_explicit_assemblages_from_the_plugin_namespace() -> None:
    record = _record()
    record["analysis"]["plugin_results"] = {
        "stage3": {"assemblages": record["analysis"].pop("assemblages")}
    }
    knot = build_knot([record], project_id="ai26")
    assert len(knot.assemblages) == 2


def test_knot_skips_unevidenced_material_and_unknown_relation() -> None:
    record = _record()
    record["analysis"]["entities"].append({"entity_id": "topic", "label": "AI topic"})
    record["analysis"]["relations"].append(
        {
            "relation_id": "r2",
            "relation_type": "co-occurs",
            "source_ref": "alice",
            "target_ref": "ai",
        }
    )
    knot = build_knot([record], project_id="ai26")
    assert all(component.label != "AI topic" for component in knot.components)
    assert len(knot.relations) == 1
    assert any("topic" in item or "co-occurs" in item for item in knot.limitations)


def test_knot_rejects_missing_relation_endpoint() -> None:
    with pytest.raises(ValidationError, match="missing components"):
        KnotAnalysis(
            project_id="ai26",
            components=[
                KnotComponent(
                    component_id="c1",
                    label="one",
                    kind="human",
                    roles=["discursive"],
                    evidence_ids=["e1"],
                    source_ids=["https://example.test/1"],
                )
            ],
            relations=[
                KnotRelation(
                    relation_id="r1",
                    source="c1",
                    target="c2",
                    kind="articulates",
                    interpretation="test",
                    evidence_ids=["e1"],
                    source_ids=["https://example.test/1"],
                )
            ],
            limitations=["test"],
        )


def test_normalization_uses_settled_registry_and_preserves_raw_label(tmp_path: Path) -> None:
    registry_path = tmp_path / "registry.jsonl"
    registry_path.write_text(
        json.dumps(
            {
                "category": "entity",
                "alias": "ACME",
                "canonical": "ACME Corporation",
                "status": "approved",
                "reviewers": ["r1", "r2", "r3"],
                "evidence": ["review-note"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    from laclaugpt_data_analysis.merge_registry import MergeRegistry

    registry = MergeRegistry.load(registry_path)
    normalized = normalize_snapshot([_record()], registry=registry)
    acme = next(
        item
        for item in normalized.records[0]["analysis"]["entities"]
        if item["entity_id"] == "acme"
    )
    assert acme["label"] == "ACME Corporation"
    assert acme["raw_label"] == "ACME"
    assert normalized.resolutions[0]["status"] == "approved"


def test_normalization_leaves_ambiguous_or_proposed_labels_unresolved(tmp_path: Path) -> None:
    registry_path = tmp_path / "registry.jsonl"
    registry_path.write_text(
        json.dumps(
            {
                "category": "entity",
                "alias": "ACME",
                "canonical": "ACME Corporation",
                "status": "proposed",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    from laclaugpt_data_analysis.merge_registry import MergeRegistry

    normalized = normalize_snapshot([_record()], registry=MergeRegistry.load(registry_path))
    acme = next(
        item
        for item in normalized.records[0]["analysis"]["entities"]
        if item["entity_id"] == "acme"
    )
    assert acme["label"] == "ACME"
    assert any(
        item["raw_label"] == "ACME" and item["status"] == "proposed"
        for item in normalized.unresolved
    )


def test_graph_preserves_heterogeneous_components_and_overlap() -> None:
    knot = build_knot([_record()], project_id="ai26")
    graph = build_assemblage_graph(knot, project_id="ai26", run_id="run-1")
    assert graph.metadata["assemblage_layer"] is True
    assert {node.kind for node in graph.nodes} >= {"human", "collective", "signifier", "assemblage"}
    assert any(edge.kind == "member-of" for edge in graph.edges)
    assert any(edge.kind == "overlaps-with" for edge in graph.edges)
    assert any(
        edge.properties.get("interpretation") for edge in graph.edges if edge.kind == "articulates"
    )
    assert all(node.provenance.evidence_ids for node in graph.nodes if node.kind != "assemblage")
    assembly_one = next(node for node in graph.nodes if node.id == "assembly-1")
    assembly_two = next(node for node in graph.nodes if node.id == "assembly-2")
    assert assembly_one.valid_to is not None
    assert assembly_two.valid_from is not None
    assert assembly_two.valid_from < assembly_one.valid_to
    graph.validate_references()


def test_portable_export_and_rag_are_attributable(tmp_path: Path) -> None:
    knot = build_knot([_record()], project_id="ai26")
    graph = build_assemblage_graph(knot, project_id="ai26", run_id="run-1")
    manifest = export_graph(graph, tmp_path / "graph", run_id="run-1")
    assert manifest["node_count"] == len(graph.nodes)
    assert (tmp_path / "graph" / "analytical_graph.json").is_file()
    assert (tmp_path / "graph" / "nodes.csv").is_file()
    assert json.loads((tmp_path / "graph" / "graph_manifest.json").read_text())[
        "graph_digest"
    ].startswith("sha256:")
    with pytest.raises(FalkorDBUnavailable):
        export_falkordb(graph, graph_name="stage3-test")

    disabled = GraphRAGRetriever(graph, enabled=False).retrieve("AI")
    assert disabled.audit.status == "disabled"
    enabled = GraphRAGRetriever(
        graph, enabled=True, authorized_project_id=graph.project_id
    ).retrieve("AI")
    assert enabled.audit.status == "ok"
    assert enabled.items
    assert enabled.items[0].canonical_id.startswith("https://")
    assert enabled.items[0].graph_path


def test_cli_dry_run_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    input_path = _write_jsonl(tmp_path / "records.jsonl", [_record()])
    before = input_path.read_bytes()
    config_path = tmp_path / "stage3.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "enabled": False,
                "project_id": "ai26",
                "graph": {"export": "json"},
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "out"
    assert (
        main(
            [
                "--config",
                str(config_path),
                "--input",
                str(input_path),
                "--output",
                str(output),
                "--dry-run",
            ]
        )
        == 0
    )
    assert not output.exists()
    assert input_path.read_bytes() == before
    assert '"dry_run": true' in capsys.readouterr().out


def test_end_to_end_writes_separate_artifacts_without_touching_input(tmp_path: Path) -> None:
    input_path = _write_jsonl(tmp_path / "records.jsonl", [_record()])
    before = input_path.read_bytes()
    config = Stage3Config(
        enabled=True,
        project_id="ai26",
        output_run_id="run-e2e",
        knot=KnotConfig(enabled=True),
        graph=GraphExportConfig(export="json"),
    )
    result = run(config, input_path=input_path, output_dir=tmp_path / "out")
    assert result.graph_nodes >= 4
    assert (tmp_path / "out" / "manifest.json").is_file()
    assert (tmp_path / "out" / "knot.json").is_file()
    assert (tmp_path / "out" / "graph" / "analytical_graph.json").is_file()
    manifest = json.loads((tmp_path / "out" / "manifest.json").read_text())
    assert manifest["record_count"] == 1
    assert manifest["input_digest"].startswith("sha256:")
    assert manifest["graph_nodes"] == result.graph_nodes
    assert input_path.read_bytes() == before


def test_core_runner_imports_without_stage3_or_graph_database() -> None:
    code = """
import sys
import laclaugpt_data_analysis.stages.runner  # noqa: F401
assert 'laclaugpt_data_analysis.stage3' not in sys.modules
assert 'falkordb' not in sys.modules
assert 'neo4j' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
