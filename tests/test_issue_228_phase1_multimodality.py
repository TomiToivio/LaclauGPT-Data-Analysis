"""#228 Phase 1: one contract across ontology, codebook, prompts, schema and storage.

Every assertion here is a way the five representations can silently disagree: a codebook field that
names a term the ontology does not define, a schema that accepts an item without evidence, a graph
mapper that writes an edge to a node it never created, a prompt that asks for fields the schema
rejects. Each is cheap to check and expensive to discover in a manuscript.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest
import yaml
from multimodality import mm_store

from laclaugpt_data_analysis.codebooks import load_codebook

REPO_ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = REPO_ROOT / "multimodality" / "ontology" / "multimodal_social_semiotics_v1.yaml"
CODEBOOK = REPO_ROOT / "codebooks" / "public" / "multimodal_semiotics_v1.yaml"
SCHEMA = REPO_ROOT / "multimodality" / "schemas" / "mm_analysis_v1.json"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "mm_analysis_synthetic_v1.json"
CYPHER = REPO_ROOT / "multimodality" / "storage" / "falkordb" / "mm_graph_v1.cypher"
PROMPTS = sorted((REPO_ROOT / "multimodality" / "system_prompts").glob("mm_stage[1-4]_*.md"))


@pytest.fixture(scope="module")
def ontology() -> dict:
    return yaml.safe_load(ONTOLOGY.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def record() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- ontology


def test_the_ontology_has_unique_ids_and_known_sources(ontology: dict) -> None:
    terms = ontology["groups"]
    assert len(terms) >= 25, (
        "Phase 1 covers modes, representation, interaction, composition, affect and discourse"
    )
    known_sources = {source["key"] for source in ontology["sources"]}
    for term_id, term in terms.items():
        assert term["definition"].strip(), f"{term_id} has no definition"
        assert term.get("evidence_required"), f"{term_id} states no evidence requirement"
        unknown = set(term.get("sources", [])) - known_sources
        assert not unknown, f"{term_id} cites unknown source keys: {unknown}"


def test_every_relation_points_at_a_defined_term(ontology: dict) -> None:
    terms = ontology["groups"]
    for relation in ontology["relations"]:
        assert relation["from"] in terms, f"relation from unknown term {relation['from']}"
        assert relation["to"] in terms, f"relation to unknown term {relation['to']}"


def test_political_extension_terms_are_flagged_and_not_page_verified(ontology: dict) -> None:
    """A term borrowed from the populism literature must not masquerade as verified."""
    for term_id in ("people_collective_subject", "antagonistic_frontier", "demand"):
        term = ontology["groups"][term_id]
        assert term.get("political_extension") is True
    assert (
        ontology["groups"]["people_collective_subject"].get("verification") == "pending_page_check"
    )


# --------------------------------------------------------------------------- codebook


def test_the_codebook_loads_under_the_shared_loader() -> None:
    codebook = load_codebook(CODEBOOK, strict=True)
    assert codebook.codebook_id == "multimodal-semiotics-public-v1"
    assert codebook.version == "1.0.0"


def test_every_codebook_ontology_reference_resolves(ontology: dict) -> None:
    payload = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))
    terms = ontology["groups"]
    for section_name, section in payload["sections"].items():
        for term_id in section.get("ontology_terms", []):
            assert term_id in terms, f"section {section_name} references undefined term {term_id}"


def test_required_sections_are_actually_present() -> None:
    payload = yaml.safe_load(CODEBOOK.read_text(encoding="utf-8"))
    missing = [name for name in payload["required_sections"] if name not in payload["sections"]]
    assert not missing, f"declared required sections are missing: {missing}"


# --------------------------------------------------------------------------- schema and fixture


def test_the_synthetic_record_validates(schema: dict, record: dict) -> None:
    jsonschema.validate(record, schema)


def test_an_observation_without_evidence_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    del broken["stages"]["stage2_actors_affect"]["participants"][0]["evidence"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_an_unmarked_stage4_interpretation_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    broken["stages"]["stage4_multimodal_discourse"]["interpretation_marked"] = False
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


def test_an_unknown_mode_is_rejected(schema: dict, record: dict) -> None:
    broken = copy.deepcopy(record)
    broken["source"]["modes_present"].append("hologram")
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)


# --------------------------------------------------------------------------- storage


def test_mongo_document_is_keyed_by_analysis_and_keeps_the_stages(record: dict) -> None:
    doc = mm_store.to_mongo_document(record, stored_at="2026-12-08T00:00:00Z")
    assert doc["_id"] == record["analysis_id"]
    assert doc["stages"] == record["stages"], "stages must not be flattened or reshaped"
    assert doc["storage"]["collection"] == mm_store.MONGO_COLLECTION
    assert doc["provenance"]["stored_at"] == "2026-12-08T00:00:00Z"


def test_graph_contains_only_declared_labels_and_types(record: dict) -> None:
    graph = mm_store.to_graph(record)
    for node in graph["nodes"]:
        assert node["label"] in mm_store.NODE_LABELS
    for edge in graph["edges"]:
        assert edge["type"] in mm_store.EDGE_TYPES


def test_every_graph_edge_endpoint_exists_as_a_node(record: dict) -> None:
    graph = mm_store.to_graph(record)
    keys = {(node["label"], tuple(sorted(node["key"].items()))) for node in graph["nodes"]}
    for edge in graph["edges"]:
        for end in (edge["from"], edge["to"]):
            label, key_name, key_value = end
            assert (label, ((key_name, key_value),)) in keys, f"dangling edge endpoint: {end}"


def test_graph_dedupes_repeated_modes(record: dict) -> None:
    graph = mm_store.to_graph(record)
    modes = [n for n in graph["nodes"] if n["label"] == "Mode"]
    assert len(modes) == len({m["key"]["name"] for m in modes})


def test_the_cypher_templates_cover_every_label_and_relationship() -> None:
    text = CYPHER.read_text(encoding="utf-8")
    for label in mm_store.NODE_LABELS:
        assert f":{label}" in text, f"no Cypher template for node label {label}"
    for edge in mm_store.EDGE_TYPES:
        assert f":{edge}]" in text, f"no Cypher template for relationship type {edge}"


# --------------------------------------------------------------------------- prompts


def test_four_stage_prompts_exist_and_name_their_schema() -> None:
    assert [p.name for p in PROMPTS] == [
        "mm_stage1_description.md",
        "mm_stage2_actors_affect.md",
        "mm_stage3_semiotic_resources.md",
        "mm_stage4_multimodal_discourse.md",
    ]
    for prompt in PROMPTS:
        text = prompt.read_text(encoding="utf-8")
        assert "multimodality/schemas/mm_analysis_v1.json" in text, (
            f"{prompt.name} does not name the schema"
        )
        assert "## Rules" in text, f"{prompt.name} states no rules"
        assert "No prose outside the JSON" in text, (
            f"{prompt.name} does not demand JSON-only output"
        )


def test_stage4_forbids_later_theory_and_stage2_forbids_felt_emotion() -> None:
    stage4 = (
        REPO_ROOT / "multimodality" / "system_prompts" / "mm_stage4_multimodal_discourse.md"
    ).read_text(encoding="utf-8")
    stage2 = (
        REPO_ROOT / "multimodality" / "system_prompts" / "mm_stage2_actors_affect.md"
    ).read_text(encoding="utf-8")
    flat4 = " ".join(stage4.split())
    flat2 = " ".join(stage2.split())
    assert "chains of equivalence" in flat4, "Stage 4 must forbid importing later theory"
    assert "belong to a later analytical step" in flat4
    assert "Never attribute a felt emotion" in flat2, "Stage 2 must forbid attributing felt emotion"


def test_existing_step_prompts_were_not_rewritten() -> None:
    """The owner asked for the previous Step 2 prompt to be kept; additions must not replace it."""
    step2 = REPO_ROOT / "multimodality" / "system_prompts" / "step_2_video_analysis.md"
    text = step2.read_text(encoding="utf-8")
    assert "You are a political scientist specializing in Ernesto Laclau" in text
    assert "Do not conduct a comprehensive Laclauian discourse analysis" in text
