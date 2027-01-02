"""Storage backends for the analytical graph: CSV, SQLite, MongoDB documents and ArangoDB."""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Protocol

from .models import AnalyticalGraph, GraphEdge, GraphNode


class GraphStore(Protocol):
    """Storage protocol a graph backend implements: write an analytical graph, read it back by project id."""

    def write(self, graph: AnalyticalGraph) -> dict[str, Any]: ...

    def read(self, project_id: str) -> AnalyticalGraph: ...


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _node_row(node: GraphNode) -> dict[str, Any]:
    payload = node.model_dump(mode="json")
    payload["properties"] = _json(payload["properties"])
    payload["provenance"] = _json(payload["provenance"])
    return payload


def _edge_row(edge: GraphEdge) -> dict[str, Any]:
    payload = edge.model_dump(mode="json")
    payload["properties"] = _json(payload["properties"])
    payload["provenance"] = _json(payload["provenance"])
    return payload


class CSVGraphStore:
    """GraphStore that writes ``nodes.csv`` and ``edges.csv`` so the graph is inspectable and round-trips losslessly."""

    def __init__(self, directory: str | Path):
        self.directory = Path(directory)

    def write(self, graph: AnalyticalGraph) -> dict[str, Any]:
        self.directory.mkdir(parents=True, exist_ok=True)
        nodes_path, edges_path = self.directory / "nodes.csv", self.directory / "edges.csv"
        node_rows = [_node_row(node) for node in graph.nodes]
        edge_rows = [_edge_row(edge) for edge in graph.edges]
        for path, rows in ((nodes_path, node_rows), (edges_path, edge_rows)):
            fieldnames = list(rows[0]) if rows else []
            with path.open("w", encoding="utf-8", newline="") as handle:
                if fieldnames:
                    writer = csv.DictWriter(handle, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(rows)
        (self.directory / "manifest.json").write_text(
            _json(
                {
                    "schema_version": graph.schema_version,
                    "project_id": graph.project_id,
                    "base_uri": graph.base_uri,
                    "metadata": graph.metadata,
                }
            ),
            encoding="utf-8",
        )
        return {"backend": "csv", "nodes": len(graph.nodes), "edges": len(graph.edges)}

    def read(self, project_id: str) -> AnalyticalGraph:
        manifest = json.loads((self.directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest["project_id"] != project_id:
            raise ValueError("Project mismatch")
        nodes = []
        edges = []
        with (self.directory / "nodes.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                row["properties"] = json.loads(row["properties"])
                row["provenance"] = json.loads(row["provenance"])
                for key in ("valid_from", "valid_to", "snapshot_id"):
                    row[key] = row[key] or None
                nodes.append(GraphNode.model_validate(row))
        with (self.directory / "edges.csv").open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                row["properties"] = json.loads(row["properties"])
                row["provenance"] = json.loads(row["provenance"])
                row["directed"] = row["directed"].lower() == "true"
                row["weight"] = float(row["weight"]) if row["weight"] else None
                for key in ("valid_from", "valid_to", "snapshot_id"):
                    row[key] = row[key] or None
                edges.append(GraphEdge.model_validate(row))
        return AnalyticalGraph(
            schema_version=manifest["schema_version"],
            project_id=manifest["project_id"],
            base_uri=manifest["base_uri"],
            nodes=nodes,
            edges=edges,
            metadata=manifest.get("metadata", {}),
        )


class SQLiteGraphStore:
    """GraphStore that persists the graph in SQLite for local querying without a server."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def write(self, graph: AnalyticalGraph) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS kg_meta (
                    project_id TEXT PRIMARY KEY, schema_version TEXT NOT NULL,
                    base_uri TEXT NOT NULL, metadata_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS kg_nodes (
                    project_id TEXT NOT NULL, id TEXT NOT NULL, payload_json TEXT NOT NULL,
                    PRIMARY KEY (project_id, id)
                );
                CREATE TABLE IF NOT EXISTS kg_edges (
                    project_id TEXT NOT NULL, id TEXT NOT NULL, source TEXT NOT NULL,
                    target TEXT NOT NULL, kind TEXT NOT NULL, payload_json TEXT NOT NULL,
                    PRIMARY KEY (project_id, id)
                );
                CREATE INDEX IF NOT EXISTS idx_kg_edges_source ON kg_edges(project_id, source);
                CREATE INDEX IF NOT EXISTS idx_kg_edges_target ON kg_edges(project_id, target);
                CREATE INDEX IF NOT EXISTS idx_kg_edges_kind ON kg_edges(project_id, kind);
                """
            )
            db.execute(
                "INSERT OR REPLACE INTO kg_meta VALUES (?, ?, ?, ?)",
                (graph.project_id, graph.schema_version, graph.base_uri, _json(graph.metadata)),
            )
            db.executemany(
                "INSERT OR REPLACE INTO kg_nodes VALUES (?, ?, ?)",
                [
                    (graph.project_id, node.id, _json(node.model_dump(mode="json")))
                    for node in graph.nodes
                ],
            )
            db.executemany(
                "INSERT OR REPLACE INTO kg_edges VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        graph.project_id,
                        edge.id,
                        edge.source,
                        edge.target,
                        edge.kind,
                        _json(edge.model_dump(mode="json")),
                    )
                    for edge in graph.edges
                ],
            )
        return {"backend": "sqlite", "nodes": len(graph.nodes), "edges": len(graph.edges)}

    def read(self, project_id: str) -> AnalyticalGraph:
        with sqlite3.connect(self.path) as db:
            meta = db.execute(
                "SELECT schema_version, base_uri, metadata_json FROM kg_meta WHERE project_id=?",
                (project_id,),
            ).fetchone()
            if meta is None:
                raise KeyError(project_id)
            nodes = [
                GraphNode.model_validate(json.loads(row[0]))
                for row in db.execute(
                    "SELECT payload_json FROM kg_nodes WHERE project_id=? ORDER BY id",
                    (project_id,),
                )
            ]
            edges = [
                GraphEdge.model_validate(json.loads(row[0]))
                for row in db.execute(
                    "SELECT payload_json FROM kg_edges WHERE project_id=? ORDER BY id",
                    (project_id,),
                )
            ]
        return AnalyticalGraph(
            schema_version=meta[0],
            project_id=project_id,
            base_uri=meta[1],
            nodes=nodes,
            edges=edges,
            metadata=json.loads(meta[2]),
        )


class MongoGraphStore:
    """Thin adapter around a pymongo Database-like object."""

    def __init__(self, database: Any, *, prefix: str = "kg"):
        self.nodes = database[f"{prefix}_nodes"]
        self.edges = database[f"{prefix}_edges"]
        self.meta = database[f"{prefix}_meta"]

    def ensure_indexes(self) -> None:
        self.nodes.create_index([("project_id", 1), ("id", 1)], unique=True)
        self.nodes.create_index([("project_id", 1), ("kind", 1)])
        self.edges.create_index([("project_id", 1), ("id", 1)], unique=True)
        self.edges.create_index([("project_id", 1), ("kind", 1)])
        self.edges.create_index([("project_id", 1), ("source", 1)])
        self.edges.create_index([("project_id", 1), ("target", 1)])
        self.edges.create_index([("project_id", 1), ("valid_from", 1)])

    def write(self, graph: AnalyticalGraph) -> dict[str, Any]:
        self.ensure_indexes()
        self.meta.replace_one(
            {"project_id": graph.project_id},
            {
                "project_id": graph.project_id,
                "schema_version": graph.schema_version,
                "base_uri": graph.base_uri,
                "metadata": graph.metadata,
            },
            upsert=True,
        )
        for node in graph.nodes:
            payload = node.model_dump(mode="json")
            self.nodes.replace_one(
                {"project_id": graph.project_id, "id": node.id},
                {"project_id": graph.project_id, **payload},
                upsert=True,
            )
        for edge in graph.edges:
            payload = edge.model_dump(mode="json")
            self.edges.replace_one(
                {"project_id": graph.project_id, "id": edge.id},
                {"project_id": graph.project_id, **payload},
                upsert=True,
            )
        return {"backend": "mongodb", "nodes": len(graph.nodes), "edges": len(graph.edges)}


class ArangoGraphStore:
    """Optional adapter around an ArangoDB database-like object.

    The caller supplies an initialized database client; python-arango is not a
    baseline dependency.
    """

    def __init__(
        self,
        database: Any,
        *,
        vertex_collection: str = "kg_nodes",
        edge_collection: str = "kg_edges",
    ):
        self.database = database
        self.vertex_collection = vertex_collection
        self.edge_collection = edge_collection

    @staticmethod
    def _key(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def write(self, graph: AnalyticalGraph) -> dict[str, Any]:
        vertices = (
            self.database.collection(self.vertex_collection)
            if self.database.has_collection(self.vertex_collection)
            else self.database.create_collection(self.vertex_collection)
        )
        edges = (
            self.database.collection(self.edge_collection)
            if self.database.has_collection(self.edge_collection)
            else self.database.create_collection(self.edge_collection, edge=True)
        )
        for node in graph.nodes:
            vertices.insert(
                {
                    "_key": self._key(f"{graph.project_id}:{node.id}"),
                    "project_id": graph.project_id,
                    **node.model_dump(mode="json"),
                },
                overwrite=True,
            )
        for edge in graph.edges:
            edges.insert(
                {
                    "_key": self._key(f"{graph.project_id}:{edge.id}"),
                    "_from": f"{self.vertex_collection}/{self._key(f'{graph.project_id}:{edge.source}')}",
                    "_to": f"{self.vertex_collection}/{self._key(f'{graph.project_id}:{edge.target}')}",
                    "project_id": graph.project_id,
                    **edge.model_dump(mode="json"),
                },
                overwrite=True,
            )
        return {"backend": "arangodb", "nodes": len(graph.nodes), "edges": len(graph.edges)}
