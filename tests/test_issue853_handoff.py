"""Issue #853 — the activation gate, the trusted upstream manifest and the Stage 1 → Stage 2 trace.

The prompt packaging itself is tested in ``test_issue853_stage1_resources.py`` (PR #855): six resources, their
bodies, their renderer. This file tests the part that was left open there:

* **activation is a study decision** — off by default, a non-boolean refused, and no report ever claims the
  runtime is wired;
* **the handoff is sealed** — Stage 2 may only cite evidence whose text digest, source and prompt set are the ones
  the manifest recorded, and every refusal is named;
* **the graph traces** — every graph node and edge cites sealed evidence, or the projection fails.

Synthetic throughout: no model is called and no live run is claimed.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from laclaugpt_data_analysis import stage1_handoff, stage1_v2_activation
from laclaugpt_data_analysis.evidence_manifest import (
    EvidenceManifest,
    ManifestError,
    PromptProvision,
    UntrustedEvidenceError,
    assert_citable,
    build_manifest,
    citation_report,
    dump_manifest,
    load_manifest,
    text_digest,
    verify,
)
from laclaugpt_data_analysis.knowledge_graph import (
    AnalyticalGraph,
    GraphEdge,
    GraphNode,
    GraphProvenance,
)

ROOT = Path(__file__).resolve().parents[1]
ACCEPTED_REFS = stage1_v2_activation.accepted_prompt_refs()


def accepted_prompts() -> list[PromptProvision]:
    return [
        PromptProvision(
            prompt_id=item["prompt_id"],
            version=item["prompt_version"],
            sha256=item["prompt_sha256"],
        )
        for item in stage1_v2_activation.accepted_provenance()
    ]


def record(
    source_id: str = "https://example.invalid/post/1",
    *,
    text: str = "A synthetic post about a data centre.",
    modes: dict[str, bool] | None = None,
    evidence: list[dict] | None = None,
    observations: list[dict] | None = None,
    project_id: str = "ai26",
) -> dict:
    return {
        "source_id": source_id,
        "project_id": project_id,
        "text": text,
        "modes": {"text": True} if modes is None else modes,
        "evidence": [
            {"evidence_id": "ev-1", "kind": "quote", "locator": "chars 0-12"},
            {"evidence_id": "ev-2", "kind": "record", "locator": "source item"},
        ]
        if evidence is None
        else evidence,
        "observations": [
            {"observation_id": "obs-1", "text": "names a data centre", "evidence_ids": ["ev-1"]}
        ]
        if observations is None
        else observations,
    }


def manifest(records: list[dict] | None = None, **kwargs) -> EvidenceManifest:
    return build_manifest(
        records or [record()], prompts=accepted_prompts(), model="test-model", **kwargs
    )


# --- the activation gate --------------------------------------------------------------------------


def test_the_accepted_set_is_the_six_packaged_resources() -> None:
    assert ACCEPTED_REFS == {
        "stage1.common:v2",
        "stage1.preprocess_transcribe:v2",
        "stage1.video_in_time:v2",
        "stage1.image_and_frame:v2",
        "stage1.semiotics_and_discourse:v2",
        "stage1.structured_output:v2",
    }
    provenance = stage1_v2_activation.accepted_provenance()
    assert len(provenance) == 6
    for entry in provenance:
        assert entry["prompt_sha256"] and entry["prompt_path"].endswith("_v2.md")
        assert entry["accepted_on"] == stage1_v2_activation.ACCEPTED_ON


def test_activation_is_off_by_default_and_refuses_a_truthy_string() -> None:
    assert stage1_v2_activation.activation_requested(None) is False
    assert stage1_v2_activation.activation_requested({}) is False
    assert stage1_v2_activation.activation_requested({"stage1_v2_prompts": False}) is False
    assert stage1_v2_activation.activation_requested({"stage1_v2_prompts": True}) is True
    with pytest.raises(ValueError, match="must be a boolean"):
        stage1_v2_activation.activation_requested({"stage1_v2_prompts": "yes"})


def test_the_activation_report_never_claims_the_runtime_is_wired() -> None:
    disabled = stage1_v2_activation.activation_report(None)
    assert (disabled["status"], disabled["runtime_wired"]) == ("disabled", False)
    requested = stage1_v2_activation.activation_report({"stage1_v2_prompts": True})
    assert (requested["status"], requested["runtime_wired"]) == ("requested_not_wired", False)
    assert len(requested["prompts"]) == 6
    assert "authorisation" in requested["next_step"]
    assert (
        json.loads(stage1_v2_activation.report_json({"stage1_v2_prompts": True}))["requested"]
        is True
    )


def test_the_locked_runtime_still_does_not_reference_the_activation_layer() -> None:
    offenders = [
        str(path.relative_to(ROOT))
        for tree in ("multimodality", "laclaugpt")
        for path in (ROOT / tree).rglob("*.py")
        if "stage1_v2_activation" in path.read_text(encoding="utf-8", errors="ignore")
    ]
    assert offenders == [], offenders


# --- the manifest ---------------------------------------------------------------------------------


def test_manifest_seals_text_evidence_observations_and_prompts() -> None:
    sealed = manifest()
    assert sealed.project_id == "ai26"
    assert sealed.digest == sealed.compute_digest()
    assert sealed.counts() == {
        "sources": 1,
        "evidence": 2,
        "observations": 1,
        "sources_without_evidence": 0,
        "prompts": 6,
    }
    assert sealed.evidence("ev-1").locator == "chars 0-12"
    assert sealed.evidence("ev-1").kind == "quote"


def test_the_digest_is_stable_and_changes_when_the_text_changes() -> None:
    first = manifest()
    assert first.digest == manifest().digest, "a rebuild of the same evidence must seal identically"
    assert manifest([record(text="A different synthetic post.")]).digest != first.digest


def test_a_tampered_manifest_is_refused_on_load(tmp_path) -> None:
    sealed = manifest()
    path = dump_manifest(sealed, tmp_path / "manifest.json")
    assert load_manifest(path).digest == sealed.digest
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["sources"][0]["text_sha256"] = text_digest("rewritten text")
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ManifestError, match="digest"):
        load_manifest(path)


def test_duplicate_evidence_ids_and_dangling_observations_are_refused() -> None:
    with pytest.raises(ValueError, match="duplicate evidence"):
        manifest(
            [
                record(
                    evidence=[
                        {"evidence_id": "ev-1", "kind": "quote", "locator": "chars 0-12"},
                        {"evidence_id": "ev-1", "kind": "quote", "locator": "chars 20-30"},
                    ]
                )
            ]
        )
    with pytest.raises(ValueError, match="unknown evidence"):
        manifest([record(observations=[{"observation_id": "obs-1", "evidence_ids": ["ev-9"]}])])


def test_a_record_whose_text_changed_after_the_manifest_is_rejected() -> None:
    result = verify(manifest(), [record(text="The post was edited afterwards.")])
    assert result.ok is False
    assert result.rejected == [
        {"source_id": "https://example.invalid/post/1", "reason": "text_changed_since_manifest"}
    ]


def test_an_unknown_source_and_a_foreign_project_are_rejected_by_name() -> None:
    result = verify(
        manifest(), [record("https://example.invalid/post/2"), record(project_id="fi27")]
    )
    reasons = {item["source_id"]: item["reason"] for item in result.rejected}
    assert reasons["https://example.invalid/post/2"] == "not_in_manifest"
    assert reasons["https://example.invalid/post/1"] == "project_mismatch"


def test_verification_requires_the_accepted_prompt_set_when_asked() -> None:
    sealed = manifest()
    assert verify(sealed, [record()], require_accepted_prompts=ACCEPTED_REFS).ok is True
    older = {ref.rsplit(":", 1)[0] + ":v1" for ref in ACCEPTED_REFS}
    refused = verify(sealed, [record()], require_accepted_prompts=older)
    assert refused.ok is False
    assert "not the accepted set" in refused.reason


def test_citations_of_untrusted_evidence_are_refused_and_counted() -> None:
    sealed = manifest()
    assert_citable(sealed, ["ev-1", "ev-2"])
    with pytest.raises(UntrustedEvidenceError, match="ev-404"):
        assert_citable(sealed, ["ev-1", "ev-404"])
    report = citation_report(sealed, ["ev-1", "ev-404"])
    assert (report.cited, report.known, report.unknown) == (2, 1, ["ev-404"])
    assert report.ok is False


def test_a_source_with_no_evidence_is_counted_not_hidden() -> None:
    sealed = manifest([record(evidence=[], observations=[])])
    assert sealed.counts()["sources_without_evidence"] == 1
    assert citation_report(sealed, []).observations_without_evidence == 0


def test_records_without_text_or_digest_are_refused() -> None:
    broken = record()
    broken.pop("text")
    with pytest.raises(ManifestError, match="neither text nor text_sha256"):
        manifest([broken])


# --- synthetic modality cases ---------------------------------------------------------------------


def test_four_modalities_carry_their_own_evidence_kinds() -> None:
    records = [
        record(
            "src:text",
            evidence=[{"evidence_id": "ev-q", "kind": "quote", "locator": "chars 0-20"}],
            observations=[{"observation_id": "obs-q", "evidence_ids": ["ev-q"]}],
        ),
        record(
            "src:transcript",
            modes={"text": True, "transcript": True},
            evidence=[
                {"evidence_id": "ev-t", "kind": "transcript_span", "locator": "00:01:02-00:01:09"}
            ],
            observations=[{"observation_id": "obs-t", "evidence_ids": ["ev-t"]}],
        ),
        record(
            "src:image",
            modes={"text": True, "image": True},
            evidence=[
                {
                    "evidence_id": "ev-i",
                    "kind": "image_region",
                    "locator": "keyframe@00:00:12 bbox 10,20,300,200",
                }
            ],
            observations=[{"observation_id": "obs-i", "evidence_ids": ["ev-i"]}],
        ),
        record(
            "src:video",
            modes={"text": True, "video": True},
            evidence=[
                {"evidence_id": "ev-v", "kind": "timecode", "locator": "00:02:10-00:02:24"},
                {
                    "evidence_id": "ev-a",
                    "kind": "audio_anchor",
                    "locator": "audio 00:02:10-00:02:16",
                },
            ],
            observations=[{"observation_id": "obs-v", "evidence_ids": ["ev-v", "ev-a"]}],
        ),
    ]
    sealed = manifest(records)
    assert sealed.counts()["sources"] == 4
    assert {item.kind for item in sealed.sources[1].evidence} == {"transcript_span"}
    assert sealed.evidence("ev-i").locator.startswith("keyframe@")
    assert sealed.sources[3].modes == {"text": True, "video": True}
    assert verify(sealed, records).ok is True


# --- handoff, graph and PROV-O --------------------------------------------------------------------


def test_handoff_keeps_only_verified_records_and_names_the_manifest() -> None:
    sealed = manifest()
    result = stage1_handoff.prepare_stage2(
        [record(), record("https://example.invalid/post/2", text="other")],
        sealed,
        require_accepted_prompts=ACCEPTED_REFS,
    )
    assert result.counts["presented"] == 2
    assert result.counts["accepted"] == 1
    assert result.counts["rejected"] == 1
    assert result.records[0]["stage1_manifest"] == sealed.digest


def graph(cited: list[str], *, node_evidence: list[str] | None = None) -> AnalyticalGraph:
    provenance = GraphProvenance(source_id="https://example.invalid/post/1", evidence_ids=cited)
    first = GraphNode(
        id="node:1",
        uri="urn:laclaugpt:node:1",
        kind="claim",
        layer="laclau",
        label="data centre",
        provenance=GraphProvenance(
            source_id="https://example.invalid/post/1",
            evidence_ids=cited if node_evidence is None else node_evidence,
        ),
    )
    second = GraphNode(
        id="node:2",
        uri="urn:laclaugpt:node:2",
        kind="signifier",
        layer="laclau",
        label="energy independence",
        provenance=GraphProvenance(source_id="https://example.invalid/post/1", evidence_ids=cited),
    )
    edge = GraphEdge(
        id="edge:1",
        uri="urn:laclaugpt:edge:1",
        source="node:1",
        target="node:2",
        kind="equivalence",
        layer="laclau",
        provenance=provenance,
    )
    return AnalyticalGraph(
        project_id="ai26", base_uri="urn:laclaugpt:", nodes=[first, second], edges=[edge]
    )


def test_a_graph_anchored_in_the_manifest_traces_cleanly() -> None:
    trace = stage1_handoff.trace_graph(graph(["ev-1", "ev-2"]), manifest())
    assert trace.ok is True
    assert (trace.nodes, trace.edges) == (2, 1)
    assert (trace.nodes_with_evidence, trace.edges_with_evidence) == (2, 1)


def test_a_graph_citing_unknown_evidence_is_refused_with_the_id() -> None:
    trace = stage1_handoff.trace_graph(graph(["ev-1", "ev-404"]), manifest())
    assert trace.ok is False
    assert trace.unknown_evidence_ids == ["ev-404"]
    with pytest.raises(UntrustedEvidenceError, match="ev-404"):
        trace.require()


def test_a_node_without_evidence_is_a_defect_not_an_absence() -> None:
    trace = stage1_handoff.trace_graph(graph(["ev-1"], node_evidence=[]), manifest())
    assert trace.nodes_without_evidence == ["node:1"]
    with pytest.raises(ManifestError, match="without evidence"):
        trace.require()


def test_the_manifest_projects_to_queryable_prov_o(tmp_path) -> None:
    pytest.importorskip("rdflib")
    sealed = manifest()
    path = stage1_handoff.dump_manifest_rdf(
        sealed, tmp_path / "manifest.ttl", base_uri="https://example.invalid/ai26/"
    )
    text = path.read_text(encoding="utf-8")
    assert "prov" in text
    for evidence_id in ("ev-1", "ev-2"):
        assert evidence_id in text
    assert sealed.digest in text
    for prompt in sealed.upstream.prompts:
        assert prompt.sha256 in text

    from rdflib import Graph

    graph_back = Graph()
    graph_back.parse(path, format="turtle")
    assert len(graph_back) > 20, "an empty graph would make the trace meaningless"
