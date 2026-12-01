"""Readable identity rules for the per-record discourse graph (#636).

The graph is a projection of canonical objects. These tests pin the small
identity helper that replaced a nested ``getattr`` chain, so the fallback from
``entity_id``/``topic_id``/label to the same canonical node stays explicit.
"""

from __future__ import annotations

from types import SimpleNamespace

from laclaugpt_data_analysis.canonical import CanonicalRecord, Entity
from laclaugpt_data_analysis.stages.graph import _object_identity, build_discourse_graph


def test_entity_identity_uses_entity_id_and_entity_type() -> None:
    entity = Entity(entity_id="actor:1", label="A researcher", entity_type="actor")
    assert _object_identity(entity) == ("actor:1", "A researcher", "actor")


def test_label_is_the_last_resort_identity_for_model_objects() -> None:
    obj = SimpleNamespace(label="AI", kind="signifier")
    assert _object_identity(obj) == ("AI", "AI", "signifier")


def test_an_object_without_identity_is_not_a_node() -> None:
    assert _object_identity(SimpleNamespace()) is None


def test_entity_identity_reaches_the_projected_graph() -> None:
    record = CanonicalRecord(
        source_url="https://example.invalid/records/1",
        content={"title": "Synthetic AI debate", "text": "AI should serve society."},
    )
    record.analysis.entities = [
        Entity(entity_id="actor:1", label="A researcher", entity_type="actor")
    ]
    graph = build_discourse_graph(record)
    node = next(node for node in graph["nodes"] if node["id"] == "actor:1")
    assert node["type"] == "actor"
    assert node["label"] == "A researcher"
