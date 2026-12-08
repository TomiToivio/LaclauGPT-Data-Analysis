"""Portable Stage 3 graph exports: JSON and CSV, with a manifest."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from ...knowledge_graph import AnalyticalGraph


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, dict | list | tuple):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return value


def _write_csv(path: Path, rows: Iterable[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _cell(row.get(key)) for key in fields})


def export_graph(
    graph: AnalyticalGraph,
    output_dir: str | Path,
    *,
    formats: Iterable[str] = ("json", "csv"),
    run_id: str = "",
) -> dict[str, Any]:
    """Write deterministic portable artefacts and return their manifest.

    ``json`` is the complete graph; the CSV files are convenience projections of
    the same objects.  No database, network or external service is involved.
    """
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    selected = tuple(dict.fromkeys(item.casefold() for item in formats))
    unknown = set(selected) - {"json", "csv"}
    if unknown:
        raise ValueError(f"unsupported portable Stage 3 export format(s): {sorted(unknown)}")
    payload = graph.model_dump(mode="json")
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    written: dict[str, str] = {}
    if "json" in selected:
        path = destination / "analytical_graph.json"
        _atomic_text(path, encoded)
        written["json"] = str(path)
    if "csv" in selected:
        nodes_path = destination / "nodes.csv"
        edges_path = destination / "edges.csv"
        _write_csv(
            nodes_path,
            payload["nodes"],
            [
                "id",
                "label",
                "kind",
                "layer",
                "assertion_kind",
                "valid_from",
                "valid_to",
                "properties",
                "provenance",
            ],
        )
        _write_csv(
            edges_path,
            payload["edges"],
            [
                "id",
                "source",
                "target",
                "kind",
                "layer",
                "assertion_kind",
                "directed",
                "valid_from",
                "valid_to",
                "properties",
                "provenance",
            ],
        )
        written["nodes_csv"] = str(nodes_path)
        written["edges_csv"] = str(edges_path)
    manifest = {
        "schema_version": "stage3-graph-export-v1",
        "project_id": graph.project_id,
        "run_id": run_id,
        "graph_schema_version": graph.schema_version,
        "node_count": len(graph.nodes),
        "edge_count": len(graph.edges),
        "graph_digest": "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
        "files": written,
    }
    _atomic_text(
        destination / "graph_manifest.json",
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
    )
    return manifest
