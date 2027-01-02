"""Publish the AI26 graph: atomic JSON file, idempotent Mongo snapshot, store readers and the inputs report."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..interoperability import DiscourseStatement
from ..knowledge_graph import (
    AnalyticalGraph,
    MongoGraphStore,
    SNARelation,
)
from ..result_selection import select_current_results
from .inputs import PROJECT_ID, _mapping
from .relations import relations_from_records
from .statements import statements_from_results


def write_json(graph: AnalyticalGraph, path: Path) -> None:
    """Atomically write the private uploadable graph; never expose a partial file."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(graph.model_dump_json(indent=2) + "\n")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def publish_mongo(graph: AnalyticalGraph, database: Any, *, replace_snapshot: bool = False) -> dict:
    """Idempotent initial/same-snapshot publish; refuse stale mixed generations.

    ``replace_snapshot`` is the operator's explicit decision to replace a *different* existing
    graph. The store only upserts, so the previous projection must be removed first or its nodes
    and edges would survive into the new snapshot. Nothing is removed unless that flag is given.
    """
    digest = hashlib.sha256(graph.model_dump_json().encode()).hexdigest()
    current = database["kg_meta"].find_one({"project_id": PROJECT_ID})
    replaced: dict[str, int] = {}
    if current and _mapping(current.get("metadata")).get("snapshot_sha256") != digest:
        if not replace_snapshot:
            raise ValueError(
                "Different existing graph: coordinate snapshot replacement with consumer"
            )
        for collection in ("kg_nodes", "kg_edges", "kg_meta"):
            replaced[collection] = (
                database[collection].delete_many({"project_id": PROJECT_ID}).deleted_count
            )
    if database["kg_meta"].find_one({"project_id": "AI26"}):
        raise ValueError("Conflicting uppercase AI26 graph already exists")
    # Refuse orphan rows from an unrelated or interrupted publication.
    for collection, elements in (("kg_nodes", graph.nodes), ("kg_edges", graph.edges)):
        expected = {element.id for element in elements}
        actual = {
            row["id"] for row in database[collection].find({"project_id": PROJECT_ID}, {"id": 1})
        }
        if actual - expected:
            raise ValueError("Existing graph contains stale IDs; no rows removed")
    payload = graph.model_copy(deep=True)
    payload.metadata["snapshot_sha256"] = digest
    payload.metadata["nodes"] = len(graph.nodes)
    payload.metadata["edges"] = len(graph.edges)
    result = MongoGraphStore(database).write(payload)
    return {**result, "replaced": replaced}


def read_collection(database: Any, collection: str, *, sort_field: str) -> list[Mapping[str, Any]]:
    """Read a whole collection in a stable order.

    The store has no portable time field: analysis results carry an epoch float in ``created_at``
    while records only carry an RFC-2822 string under ``source.created_at``. Rather than pretend a
    common time filter exists, the snapshot is the whole store and the metadata reports its counts.
    """
    if collection.endswith("analysis_results"):
        # One current result per source; a re-analysis is history, not a second document (#757).
        return select_current_results(
            database[collection],
            project_id=PROJECT_ID,
        )
    return list(database[collection].find({}, {"_id": 0}).sort(sort_field, 1))


def store_inputs(
    documents: Iterable[Mapping[str, Any]],
    records: Iterable[Mapping[str, Any]],
    *,
    project_id: str = PROJECT_ID,
) -> tuple[list[DiscourseStatement], list[SNARelation], dict[str, Any]]:
    """The typed inputs and the honest report of what the store did and did not provide."""
    stored = statements_from_results(documents)
    observed = relations_from_records(records, project_id=project_id)
    return (
        stored.statements,
        observed.relations,
        {
            "statements": stored.summary(),
            "relations": observed.summary(),
            "notes": [*stored.notes, *observed.notes],
        },
    )
