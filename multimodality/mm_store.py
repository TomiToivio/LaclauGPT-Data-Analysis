"""Storage mappings for the Phase 1 multimodal analysis record (#228).

One validated record (``multimodality/schemas/mm_analysis_v1.json``) is written twice:

* **MongoDB** — one document per analysis, keyed by ``analysis_id``, with the four stages kept as
  their own sub-documents and the provenance alongside them. The stages are *not* flattened: a
  segment means nothing without its timestamps, and a semiotic resource means nothing without the
  segment that evidences it.
* **FalkorDB** — the same record as a small graph, so that resources, participants and discourses
  can be traversed across artefacts. Only what is traversable becomes a node: the record's prose
  stays in Mongo.

The mapping is deliberately lossless in one direction only: the graph does not hold every field, and
nothing reconstructs a record from the graph. That is a design choice, not an omission — a graph is
an index over the analysis, not its archive.

Usage::

    from multimodality.mm_store import to_mongo_document, to_graph
    doc = to_mongo_document(record, stored_at="2026-12-08T00:00:00Z")
    graph = to_graph(record)   # {"nodes": [...], "edges": [...]}
"""

from __future__ import annotations

from typing import Any

#: Mongo collection holding one document per analysis.
MONGO_COLLECTION = "multimodal_analyses"

#: FalkorDB graph name (one graph per project; AI26 uses its own key elsewhere).
GRAPH_NAME = "multimodal"

#: Node labels written by :func:`to_graph`.
NODE_LABELS = (
    "Analysis",
    "Artefact",
    "Segment",
    "Participant",
    "SemioticResource",
    "Mode",
    "Discourse",
    "Genre",
)

#: Relationship types written by :func:`to_graph`.
EDGE_TYPES = (
    "DESCRIBES",
    "HAS_SEGMENT",
    "DEPICTS",
    "REALISES",
    "IN_MODE",
    "ARTICULATES",
    "IN_GENRE",
    "INTERACTS_WITH",
)


def to_mongo_document(record: dict[str, Any], *, stored_at: str) -> dict[str, Any]:
    """Return the Mongo document for one validated record.

    ``_id`` is the analysis id, so re-storing the same analysis upserts rather than duplicates.
    """
    provenance = dict(record["provenance"])
    provenance.setdefault("stored_at", stored_at)
    return {
        "_id": record["analysis_id"],
        "schema_version": record["schema_version"],
        "source": record["source"],
        "stages": record["stages"],
        "provenance": provenance,
        "review": record["review"],
        "storage": {
            "collection": MONGO_COLLECTION,
            "graph": GRAPH_NAME,
            "stored_at": stored_at,
        },
    }


def to_graph(record: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return ``{"nodes": [...], "edges": [...]}`` for the FalkorDB mapping.

    Node keys mirror the Cypher MERGE templates in ``storage/falkordb/mm_graph_v1.cypher``.
    """
    analysis_id = record["analysis_id"]
    source = record["source"]
    stages = record["stages"]

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    nodes.append(
        {
            "label": "Analysis",
            "key": {"analysis_id": analysis_id},
            "props": {
                "schema_version": record["schema_version"],
                "review_status": record["review"]["status"],
                "ontology_version": record["provenance"]["ontology_version"],
            },
        }
    )
    nodes.append(
        {
            "label": "Artefact",
            "key": {"record_id": source["record_id"]},
            "props": {"platform": source.get("platform", ""), "media_type": source["media_type"]},
        }
    )
    edges.append(
        {
            "type": "DESCRIBES",
            "from": ("Analysis", "analysis_id", analysis_id),
            "to": ("Artefact", "record_id", source["record_id"]),
        }
    )

    for mode in source.get("modes_present", []):
        nodes.append({"label": "Mode", "key": {"name": mode}, "props": {}})

    for n, segment in enumerate(stages["stage1_description"]["segments"], start=1):
        seg_id = f"{analysis_id}#seg{n}"
        nodes.append(
            {
                "label": "Segment",
                "key": {"segment_id": seg_id},
                "props": {
                    "start": segment["start"],
                    "end": segment["end"],
                    "visual_content": segment["visual_content"],
                },
            }
        )
        edges.append(
            {
                "type": "HAS_SEGMENT",
                "from": ("Analysis", "analysis_id", analysis_id),
                "to": ("Segment", "segment_id", seg_id),
            }
        )

    for participant in stages["stage2_actors_affect"]["participants"]:
        pid = f"{analysis_id}#{participant['id']}"
        nodes.append(
            {
                "label": "Participant",
                "key": {"participant_id": pid},
                "props": {
                    "kind": participant["kind"],
                    "role": participant.get("role", ""),
                    "description": participant["description"],
                },
            }
        )
        edges.append(
            {
                "type": "DEPICTS",
                "from": ("Analysis", "analysis_id", analysis_id),
                "to": ("Participant", "participant_id", pid),
            }
        )

    for interaction in stages["stage2_actors_affect"]["interactions"]:
        ids = [f"{analysis_id}#{pid}" for pid in interaction["participant_ids"]]
        for left, right in zip(ids, ids[1:], strict=False):
            edges.append(
                {
                    "type": "INTERACTS_WITH",
                    "from": ("Participant", "participant_id", left),
                    "to": ("Participant", "participant_id", right),
                }
            )

    for resource in stages["stage3_semiotic_resources"]["resources"]:
        # A resource's mode may not appear in source.modes_present (a still image inside a video,
        # for example), so every referenced mode gets its node here.
        nodes.append({"label": "Mode", "key": {"name": resource["mode"]}, "props": {}})
        rid = f"{analysis_id}#{resource['id']}"
        nodes.append(
            {
                "label": "SemioticResource",
                "key": {"resource_id": rid},
                "props": {
                    "resource": resource["resource"],
                    "signifier": resource["signifier"],
                    "signified": resource["signified"],
                    "mode": resource["mode"],
                    "metafunction": resource["metafunction"],
                },
            }
        )
        edges.append(
            {
                "type": "REALISES",
                "from": ("Analysis", "analysis_id", analysis_id),
                "to": ("SemioticResource", "resource_id", rid),
            }
        )
        edges.append(
            {
                "type": "IN_MODE",
                "from": ("SemioticResource", "resource_id", rid),
                "to": ("Mode", "name", resource["mode"]),
            }
        )

    stage4 = stages["stage4_multimodal_discourse"]
    discourse_label = stage4["discourse_candidate"]["statement"]
    nodes.append({"label": "Discourse", "key": {"label": discourse_label}, "props": {}})
    edges.append(
        {
            "type": "ARTICULATES",
            "from": ("Analysis", "analysis_id", analysis_id),
            "to": ("Discourse", "label", discourse_label),
        }
    )

    genre_label = stage4["genre"]["label"]
    nodes.append({"label": "Genre", "key": {"label": genre_label}, "props": {}})
    edges.append(
        {
            "type": "IN_GENRE",
            "from": ("Discourse", "label", discourse_label),
            "to": ("Genre", "label", genre_label),
        }
    )

    return {"nodes": _dedupe(nodes), "edges": edges}


def _dedupe(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop repeated identical node keys (modes, in practice), keeping first occurrence."""
    seen: set[tuple[str, tuple[tuple[str, Any], ...]]] = set()
    out: list[dict[str, Any]] = []
    for node in nodes:
        key = (node["label"], tuple(sorted(node["key"].items())))
        if key in seen:
            continue
        seen.add(key)
        out.append(node)
    return out


def mongo_index_spec() -> list[tuple[str, int]]:
    """Indexes the analysis collection needs: by artefact and by review status."""
    return [("source.record_id", 1), ("review.status", 1)]
