"""Optional RDF GraphRAG context retrieval and the fail-isolated RDF materialization plugin."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from ..canonical import CanonicalRecord
from .config import DCTERMS, LACLAUGPT, PROV, RDF_PROFILE_VERSION, _require_rdflib, rdf_config
from .materialize import _project_id, materialize_record
from .stores import RDFStore, build_store
from .validation import ValidationReport, serialize_dataset, validate_dataset


@dataclass(frozen=True)
class RDFContext:
    text: str
    source_ids: tuple[str, ...]
    graph_paths: tuple[str, ...]
    provenance: dict[str, Any]


def retrieve_subgraph(
    dataset, *, project_id: str, seed: str, max_nodes: int = 40, max_edges: int = 80
) -> RDFContext:
    """Return a bounded project-scoped subgraph with retrieval provenance."""
    rdflib = _require_rdflib()
    seed_cf = seed.casefold()
    triples: list[tuple[Any, Any, Any]] = []
    paths: list[str] = []
    nodes: set[str] = set()
    source_ids: set[str] = set()
    project_graphs = [
        g for g in dataset.graphs() if project_id.casefold() in str(g.identifier).casefold()
    ]
    for graph in project_graphs:
        for triple in graph:
            if seed_cf in str(triple[0]).casefold() or seed_cf in str(triple[2]).casefold():
                triples.append(triple)
                paths.append(f"{graph.identifier} :: {triple[0]} -> {triple[1]} -> {triple[2]}")
                nodes.update((str(triple[0]), str(triple[2])))
                if len(triples) >= max_edges or len(nodes) >= max_nodes:
                    break
    frontier = [
        term
        for triple in triples
        for term in (triple[0], triple[2])
        if isinstance(term, rdflib.URIRef)
    ]
    for node in frontier:
        if len(triples) >= max_edges or len(nodes) >= max_nodes:
            break
        for graph in project_graphs:
            for triple in list(graph.triples((node, None, None))) + list(
                graph.triples((None, None, node))
            ):
                if triple not in triples:
                    triples.append(triple)
                    paths.append(f"{graph.identifier} :: {triple[0]} -> {triple[1]} -> {triple[2]}")
                    nodes.update((str(triple[0]), str(triple[2])))
                if len(triples) >= max_edges or len(nodes) >= max_nodes:
                    break
    identifier = rdflib.URIRef(f"{DCTERMS}identifier")
    for graph in project_graphs:
        for value in graph.objects(None, identifier):
            if str(value).startswith(("http://", "https://")):
                source_ids.add(str(value))
    return RDFContext(
        text="\n".join(f"{s} | {p} | {o}" for s, p, o in triples),
        source_ids=tuple(sorted(source_ids)),
        graph_paths=tuple(paths[:max_edges]),
        provenance={
            "provider": "rdf-graphrag",
            "project_id": project_id,
            "seed": seed,
            "max_nodes": max_nodes,
            "max_edges": max_edges,
        },
    )


def import_profile_dataset(dataset) -> list[dict[str, Any]]:
    """Import the portable source/articulation subset for semantic round-trip checks."""
    rdflib = _require_rdflib()
    dct, ns, prov = rdflib.Namespace(DCTERMS), rdflib.Namespace(LACLAUGPT), rdflib.Namespace(PROV)
    results: list[dict[str, Any]] = []
    for graph in dataset.graphs():
        for source in graph.subjects(rdflib.namespace.RDF.type, prov.Entity):
            ids = [str(x) for x in graph.objects(source, dct.identifier)]
            urls = [x for x in ids if x.startswith(("http://", "https://"))]
            if urls:
                results.append(
                    {
                        "kind": "source",
                        "source_url": urls[0],
                        "identifiers": ids,
                        "graph": str(graph.identifier),
                    }
                )
        for art in graph.subjects(rdflib.namespace.RDF.type, ns.Articulation):
            results.append(
                {
                    "kind": "articulation",
                    "id": next((str(x) for x in graph.objects(art, dct.identifier)), str(art)),
                    "relation_type": next(
                        (str(x) for x in graph.objects(art, dct.type)), "articulation"
                    ),
                    "endpoints": [str(x) for x in graph.objects(art, ns.articulates)],
                    "review_state": next(
                        (str(x) for x in graph.objects(art, ns.reviewState)), "PROVISIONAL"
                    ),
                    "generated_by": [str(x) for x in graph.objects(art, prov.wasGeneratedBy)],
                    "evidence": [str(x) for x in graph.objects(art, ns.hasEvidence)],
                }
            )
    return results


def run_optional_rdf_postprocess(
    record: CanonicalRecord,
    *,
    project_config: dict[str, Any] | None,
    project_profile: str = "generic",
    store: RDFStore | None = None,
) -> CanonicalRecord:
    """Project-gated materialization with required/optional failure semantics."""
    config = rdf_config(project_config)
    if not config.enabled:
        return record
    project_id = _project_id(project_config, project_profile)
    try:
        dataset = materialize_record(record, project_id=project_id, base_uri=config.base_uri)
        shapes = config.validation.shapes_path if config.validation.shacl else None
        report = (
            validate_dataset(dataset, shapes_path=shapes)
            if config.validation.shacl
            else ValidationReport(True)
        )
        if not report.conforms:
            raise ValueError(
                "RDF SHACL validation failed: " + "; ".join(x.message for x in report.issues)
            )
        serializations = {fmt: serialize_dataset(dataset, fmt) for fmt in config.formats}
        sink = store
        if sink is None and (config.store.backend.casefold() != "file" or config.store.path):
            sink = build_store(config.store)
        store_result = sink.add(dataset) if sink is not None else None
        record.analysis.plugin_results["rdf"] = {
            "schema": "laclaugpt-rdf-projection-v1",
            "project_id": project_id,
            "canonical_schema_version": record.schema_version,
            "rdf_profile_version": RDF_PROFILE_VERSION,
            "triple_count": sum(len(g) for g in dataset.graphs()),
            "named_graphs": sorted(str(g.identifier) for g in dataset.graphs()),
            "validation": {
                "conforms": report.conforms,
                "issues": [x.__dict__ for x in report.issues],
            },
            "serializations": serializations,
            "store": store_result,
            "graphrag_enabled": config.graphrag.enabled,
        }
    except Exception as exc:
        record.analysis.plugin_failures["rdf"] = {
            "error": type(exc).__name__,
            "message": str(exc),
            "required": config.required,
        }
        if config.required:
            raise
    return record


class RDFMaterializationPlugin:
    """Adapter for the generic plugin runtime; callers still gate it with project settings."""

    @property
    def spec(self):
        from ..plugin_pipeline import PluginSpec

        return PluginSpec(
            name="rdf_materialization",
            version=RDF_PROFILE_VERSION,
            method_id="rdf_interoperability_projection",
            method_version=RDF_PROFILE_VERSION,
            scope="record",
            requires=frozenset({"canonical_record"}),
            produces=frozenset({"rdf_projection"}),
            deterministic=True,
            config_schema_version="1",
        )

    def process(
        self, record: CanonicalRecord, context, config: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        project_config = {"project_id": context.project_id, "analysis": {"rdf": dict(config)}}
        run_optional_rdf_postprocess(record, project_config=project_config)
        if "rdf" in record.analysis.plugin_failures:
            raise RuntimeError(record.analysis.plugin_failures["rdf"]["message"])
        return record.analysis.plugin_results.get("rdf", {"enabled": False})
