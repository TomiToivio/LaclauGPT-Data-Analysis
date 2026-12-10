"""Stage 1 → Stage 2 handoff and evidence traceability (#853).

Two questions this module answers with a check rather than a promise.

**May this record go to Stage 2?** Only if the manifest that sealed it still matches: same text digest, same
project, and — when the caller asks for it — a prompt set that is the accepted Stage 1 v2 set. A record that fails
is *listed* with its reason, never dropped quietly, because a handoff that silently shrinks is a corpus that
silently changes.

**Does every claim still point at evidence?** A node or edge in the analytical graph, and every triple projected
from it, must cite evidence that the manifest contains. A graph with an unanchored node is not wrong because the
projection failed; it is wrong because something asserted a claim without a source, and the trace names which
node. The manifest itself is also written as PROV-O, so a reviewer can query which prompts and which source text
produced the evidence a graph relies on.

Nothing here calls a model, reads the network or writes to a store.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Mapping

from pydantic import BaseModel, Field

from .evidence_manifest import (
    EvidenceManifest,
    ManifestError,
    UntrustedEvidenceError,
    Verification,
    assert_citable,
    verify,
)
from .knowledge_graph import AnalyticalGraph

PROV = "http://www.w3.org/ns/prov#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
DCTERMS = "http://purl.org/dc/terms/"


class HandoffResult(BaseModel):
    """Records cleared for Stage 2, and the ones that were not, with reasons."""

    records: list[dict[str, Any]] = Field(default_factory=list)
    verification: Verification
    counts: dict[str, int] = Field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.verification.ok


def prepare_stage2(
    records: Iterable[Mapping[str, Any]],
    manifest: EvidenceManifest,
    *,
    require_accepted_prompts: set[str] | None = None,
) -> HandoffResult:
    """Filter Stage 1 output to what the manifest vouches for, and record what was refused.

    Each passed record gains a ``stage1_manifest`` field carrying the manifest digest, so a Stage 2 row can say
    which sealed handoff it came from rather than only which source.
    """
    materialised = [dict(record) for record in records]
    verification = verify(manifest, materialised, require_accepted_prompts=require_accepted_prompts)
    if not verification.ok and not verification.accepted:
        raise ManifestError(verification.reason or "no record passed verification")
    refused = {item["source_id"] for item in verification.rejected}
    kept = [
        {**record, "stage1_manifest": manifest.digest}
        for record in materialised
        if str(record.get("source_id", "")) in verification.accepted
        and str(record.get("source_id", "")) not in refused
    ]
    return HandoffResult(
        records=kept,
        verification=verification,
        counts={
            "presented": len(materialised),
            "accepted": len(kept),
            "rejected": len(verification.rejected),
            "evidence_in_manifest": len(manifest.evidence_ids),
        },
    )


class GraphTrace(BaseModel):
    """Whether an analytical graph's claims are anchored in the manifest's evidence."""

    nodes: int
    edges: int
    nodes_with_evidence: int
    edges_with_evidence: int
    unknown_evidence_ids: list[str] = Field(default_factory=list)
    nodes_without_evidence: list[str] = Field(default_factory=list)
    edges_without_evidence: list[str] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        return (
            not self.unknown_evidence_ids
            and not self.nodes_without_evidence
            and not self.edges_without_evidence
        )

    def require(self) -> GraphTrace:
        if self.unknown_evidence_ids:
            raise UntrustedEvidenceError(
                f"graph cites evidence not in the manifest: {self.unknown_evidence_ids}"
            )
        if self.nodes_without_evidence or self.edges_without_evidence:
            raise ManifestError(
                "graph asserts claims without evidence: "
                f"nodes {self.nodes_without_evidence}, edges {self.edges_without_evidence}"
            )
        return self


def trace_graph(graph: AnalyticalGraph, manifest: EvidenceManifest) -> GraphTrace:
    """Collect every evidence id the graph cites and check that the manifest contains it."""
    node_evidence = {node.id: list(node.provenance.evidence_ids) for node in graph.nodes}
    edge_evidence = {edge.id: list(edge.provenance.evidence_ids) for edge in graph.edges}
    cited = [ref for refs in [*node_evidence.values(), *edge_evidence.values()] for ref in refs]
    unknown = sorted({ref for ref in cited if manifest.evidence(ref) is None})
    return GraphTrace(
        nodes=len(graph.nodes),
        edges=len(graph.edges),
        nodes_with_evidence=sum(1 for refs in node_evidence.values() if refs),
        edges_with_evidence=sum(1 for refs in edge_evidence.values() if refs),
        unknown_evidence_ids=unknown,
        nodes_without_evidence=sorted(
            [node_id for node_id, refs in node_evidence.items() if not refs]
        ),
        edges_without_evidence=sorted(
            [edge_id for edge_id, refs in edge_evidence.items() if not refs]
        ),
    )


def assert_citations_are_trusted(manifest: EvidenceManifest, evidence_ids: Iterable[str]) -> None:
    """Convenience wrapper for a Stage 2 citation list."""
    assert_citable(manifest, evidence_ids)


def _rdflib() -> Any:
    try:
        import rdflib

        return rdflib
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise ManifestError(
            "rdflib is required for the manifest projection; install the 'rdf' extra"
        ) from error


def manifest_to_rdf(manifest: EvidenceManifest, *, base_uri: str) -> Any:
    """Project the manifest as PROV-O, so provenance is queryable rather than only readable.

    The shape is deliberately small: a Stage 1 activity that used prompts and produced sources; a source entity
    carrying its text digest; an evidence entity per citation carrying its kind and locator; an observation
    entity per claim, ``prov:used`` the evidence it rests on.
    """
    _rdflib()
    from rdflib import Graph, Literal, Namespace, URIRef

    graph = Graph()
    prov = Namespace(PROV)
    dcterms = Namespace(DCTERMS)
    lac = Namespace(base_uri.rstrip("/") + "/")
    graph.bind("prov", prov)
    graph.bind("dcterms", dcterms)
    graph.bind("laclaugpt", lac)

    def iri(*parts: str) -> Any:
        from urllib.parse import quote

        return URIRef(
            base_uri.rstrip("/") + "/" + "/".join(quote(str(part), safe="") for part in parts)
        )

    manifest_node = iri("manifest", manifest.digest)
    graph.add((manifest_node, URIRef(RDF + "type"), prov.Entity))
    graph.add((manifest_node, dcterms.identifier, Literal(manifest.digest)))
    graph.add((manifest_node, lac.projectId, Literal(manifest.project_id)))
    graph.add((manifest_node, lac.manifestVersion, Literal(manifest.manifest_version)))

    activity = iri("activity", "stage1", manifest.digest)
    graph.add((activity, URIRef(RDF + "type"), prov.Activity))
    graph.add((activity, lac.model, Literal(manifest.upstream.model or "unspecified")))
    for prompt in manifest.upstream.prompts:
        prompt_node = iri("prompt", prompt.prompt_id, prompt.version)
        graph.add((prompt_node, URIRef(RDF + "type"), prov.Entity))
        graph.add(
            (prompt_node, dcterms.identifier, Literal(f"{prompt.prompt_id}:{prompt.version}"))
        )
        graph.add((prompt_node, lac.sha256, Literal(prompt.sha256)))
        graph.add((activity, prov.used, prompt_node))

    for source in manifest.sources:
        source_node = iri("source", source.source_id)
        graph.add((source_node, URIRef(RDF + "type"), prov.Entity))
        graph.add((source_node, lac.sha256, Literal(source.text_sha256)))
        graph.add((source_node, lac.projectId, Literal(source.project_id)))
        graph.add((activity, prov.generated, source_node))
        graph.add((manifest_node, prov.hadMember, source_node))
        for mode, present in sorted(source.modes.items()):
            graph.add((source_node, iri("vocab", "mode", mode), Literal(bool(present))))
        for item in source.evidence:
            evidence_node = iri("evidence", item.evidence_id)
            graph.add((evidence_node, URIRef(RDF + "type"), prov.Entity))
            graph.add((evidence_node, lac.evidenceKind, Literal(item.kind)))
            graph.add((evidence_node, lac.locator, Literal(item.locator)))
            graph.add((evidence_node, prov.wasDerivedFrom, source_node))
        for observation in source.observations:
            observation_node = iri("observation", observation.observation_id)
            graph.add((observation_node, URIRef(RDF + "type"), prov.Entity))
            graph.add((observation_node, lac.evidenceKind, Literal("observation")))
            if observation.text:
                graph.add((observation_node, dcterms.description, Literal(observation.text)))
            for evidence_id in observation.evidence_ids:
                graph.add((observation_node, prov.used, iri("evidence", evidence_id)))
            graph.add((source_node, lac.observation, observation_node))
    return graph


def dump_manifest_rdf(manifest: EvidenceManifest, path: str | Path, *, base_uri: str) -> Path:
    """Write the PROV-O projection as Turtle."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    manifest_to_rdf(manifest, base_uri=base_uri).serialize(
        destination=str(destination), format="turtle"
    )
    return destination


__all__ = [
    "GraphTrace",
    "HandoffResult",
    "assert_citations_are_trusted",
    "dump_manifest_rdf",
    "manifest_to_rdf",
    "prepare_stage2",
    "trace_graph",
]
