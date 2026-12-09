"""The small, deterministic Stage 3 pipeline used by the CLI and tests."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .assemblage.build import build_assemblage_graph
from .config import Stage3Config
from .export.portable import export_graph
from .knot.from_analyses import build_knot
from .knot.schema import KnotAnalysis
from .normalize import normalize_snapshot
from .rag.query import GraphRAGRetriever
from .snapshot import SnapshotError, Stage3Snapshot, load_snapshot, write_manifest


class Stage3Unavailable(RuntimeError):
    """A requested optional backend is not implemented or not available."""


@dataclass(frozen=True, slots=True)
class Stage3Result:
    snapshot: Stage3Snapshot
    knot: KnotAnalysis
    graph_nodes: int
    graph_edges: int
    output_dir: str
    dry_run: bool
    normalization_status: str
    rag_status: str
    export_manifest: dict[str, Any] | None


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _atomic_jsonl(path: Path, records: tuple[dict[str, Any], ...]) -> None:
    _atomic_text(
        path,
        "\n".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True, default=str)
            for record in records
        )
        + "\n",
    )


def run(
    config: Stage3Config,
    *,
    input_path: str | Path,
    output_dir: str | Path,
    dry_run: bool = False,
) -> Stage3Result:
    """Run the local Stage 3 chain; no network, graph DB or LLM is used."""
    if not config.enabled and not dry_run:
        raise Stage3Unavailable("Stage 3 is disabled; pass --dry-run to inspect the plan")
    if config.enabled and not config.knot.enabled:
        raise Stage3Unavailable("Stage 3 is enabled but the knot plugin is disabled")
    if config.knot.use_llm:
        raise Stage3Unavailable("Stage 3 LLM extraction is blocked pending Tomi's prompt handoff")
    if config.rag.enabled and config.rag.mode not in {"local"}:
        raise Stage3Unavailable(
            f"RAG mode {config.rag.mode!r} is not available in this local Stage 3 implementation"
        )
    if config.graph.export in {"mongo", "falkordb"}:
        raise Stage3Unavailable(
            f"{config.graph.export} export is not enabled in this local Stage 3 implementation"
        )
    snapshot = load_snapshot(
        input_path,
        project_id=config.project_id,
        source_ids=config.source_ids or None,
    )
    registry = None
    if config.normalization.enabled:
        if not config.normalization.registry_path:
            raise SnapshotError("normalization.enabled requires normalization.registry_path")
        from ..merge_registry import MergeRegistry

        registry = MergeRegistry.load(
            config.normalization.registry_path,
            expected_sha256=config.normalization.registry_sha256 or None,
        )
    normalized = normalize_snapshot(snapshot.records, registry=registry)
    knot = build_knot(normalized.records, project_id=config.project_id)
    graph = build_assemblage_graph(
        knot,
        project_id=config.project_id,
        run_id=config.output_run_id or "stage3-local",
        base_uri=config.graph.base_uri,
    )
    graph.metadata["input_run_id"] = config.input_run_id
    rag = GraphRAGRetriever(
        graph, enabled=config.rag.enabled, authorized_project_id=config.project_id
    )
    rag_status = rag.retrieve("stage3", top_k=1).audit.status
    if dry_run:
        return Stage3Result(
            snapshot=snapshot,
            knot=knot,
            graph_nodes=len(graph.nodes),
            graph_edges=len(graph.edges),
            output_dir=str(output_dir),
            dry_run=True,
            normalization_status=normalized.status,
            rag_status=rag_status,
            export_manifest=None,
        )

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    _atomic_jsonl(destination / "normalized_records.jsonl", normalized.records)
    _atomic_text(
        destination / "knot.json",
        json.dumps(knot.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, indent=2)
        + "\n",
    )
    export_manifest = None
    if config.graph.export in {"json", "csv"}:
        export_manifest = export_graph(
            graph,
            destination / "graph",
            formats=(config.graph.export,),
            run_id=config.output_run_id,
        )
    _atomic_text(
        destination / "normalization.json",
        json.dumps(
            {
                "status": normalized.status,
                "resolutions": list(normalized.resolutions),
                "unresolved": list(normalized.unresolved),
            },
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
    )
    _atomic_text(
        destination / "rag.json",
        json.dumps(
            {"enabled": config.rag.enabled, "mode": config.rag.mode, "status": rag_status},
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        + "\n",
    )
    write_manifest(
        snapshot,
        destination,
        run_id=config.output_run_id,
        extra={
            "graph_nodes": len(graph.nodes),
            "graph_edges": len(graph.edges),
            "export_manifest": export_manifest,
            "normalization_status": normalized.status,
            "rag_status": rag_status,
            "generated_at": datetime.now(UTC).isoformat(),
        },
    )
    return Stage3Result(
        snapshot=snapshot,
        knot=knot,
        graph_nodes=len(graph.nodes),
        graph_edges=len(graph.edges),
        output_dir=str(destination),
        dry_run=False,
        normalization_status=normalized.status,
        rag_status=rag_status,
        export_manifest=export_manifest,
    )
