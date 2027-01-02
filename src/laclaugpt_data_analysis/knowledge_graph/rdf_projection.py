"""RDF/Linked Data projection of the analytical graph (RDFLib dataset and serialization)."""

from __future__ import annotations

import urllib.parse

from ..rdf import LACLAUGPT, PROV, stable_uri
from .models import AnalyticalGraph


def graph_to_rdf(graph: AnalyticalGraph):
    """Convert the common graph contract to an RDFLib Dataset."""
    try:
        import rdflib
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("RDF export requires the 'rdf' optional dependencies") from exc
    dataset = rdflib.Dataset()
    rdf = rdflib.namespace.RDF
    ns = rdflib.Namespace(LACLAUGPT)
    prov = rdflib.Namespace(PROV)
    dct = rdflib.namespace.DCTERMS
    for prefix, namespace in {"laclaugpt": ns, "prov": prov, "dcterms": dct}.items():
        dataset.bind(prefix, namespace)
    named = dataset.graph(
        rdflib.URIRef(
            stable_uri(graph.base_uri, graph.project_id, "graph", f"kg:{graph.schema_version}")
        )
    )
    by_id = {node.id: rdflib.URIRef(node.uri) for node in graph.nodes}
    for node in graph.nodes:
        subject = by_id[node.id]
        named.add((subject, rdf.type, rdflib.URIRef(f"{LACLAUGPT}{urllib.parse.quote(node.kind)}")))
        named.add((subject, dct.identifier, rdflib.Literal(node.id)))
        named.add((subject, ns.layer, rdflib.Literal(node.layer)))
        named.add((subject, ns.assertionKind, rdflib.Literal(node.assertion_kind)))
        if node.label:
            named.add((subject, rdflib.namespace.RDFS.label, rdflib.Literal(node.label)))
        if node.provenance.source_url:
            named.add(
                (
                    subject,
                    prov.wasDerivedFrom,
                    rdflib.URIRef(
                        stable_uri(
                            graph.base_uri, graph.project_id, "source", node.provenance.source_url
                        )
                    ),
                )
            )
        if node.provenance.run_id:
            named.add(
                (
                    subject,
                    prov.wasGeneratedBy,
                    rdflib.URIRef(
                        stable_uri(
                            graph.base_uri, graph.project_id, "activity", node.provenance.run_id
                        )
                    ),
                )
            )
    for edge in graph.edges:
        relation = rdflib.URIRef(edge.uri)
        named.add((relation, rdf.type, ns.GraphRelation))
        named.add((relation, dct.identifier, rdflib.Literal(edge.id)))
        named.add((relation, ns.source, by_id[edge.source]))
        named.add((relation, ns.target, by_id[edge.target]))
        named.add((relation, ns.relationType, rdflib.Literal(edge.kind)))
        named.add((relation, ns.layer, rdflib.Literal(edge.layer)))
        named.add((relation, ns.assertionKind, rdflib.Literal(edge.assertion_kind)))
        named.add((relation, ns.directed, rdflib.Literal(edge.directed)))
        if edge.weight is not None:
            named.add((relation, ns.weight, rdflib.Literal(edge.weight)))
        if edge.provenance.source_url:
            named.add(
                (
                    relation,
                    prov.wasDerivedFrom,
                    rdflib.URIRef(
                        stable_uri(
                            graph.base_uri, graph.project_id, "source", edge.provenance.source_url
                        )
                    ),
                )
            )
        if edge.provenance.run_id:
            named.add(
                (
                    relation,
                    prov.wasGeneratedBy,
                    rdflib.URIRef(
                        stable_uri(
                            graph.base_uri, graph.project_id, "activity", edge.provenance.run_id
                        )
                    ),
                )
            )
        for evidence_id in edge.provenance.evidence_ids:
            named.add(
                (
                    relation,
                    ns.hasEvidence,
                    rdflib.URIRef(
                        stable_uri(graph.base_uri, graph.project_id, "evidence", evidence_id)
                    ),
                )
            )
    return dataset


def serialize_graph_rdf(graph: AnalyticalGraph, format_name: str = "json-ld") -> str:
    """Serialize an analytical graph as RDF in the requested format (``json-ld``, ``turtle``, ``nquads``, ``trig``)."""
    dataset = graph_to_rdf(graph)
    normalized = {"jsonld": "json-ld", "ttl": "turtle", "nq": "nquads"}.get(
        format_name.casefold(), format_name.casefold()
    )
    if normalized in {"nquads", "trig"}:
        return dataset.serialize(format=normalized)
    union = dataset.graph()
    for named in dataset.graphs():
        for triple in named:
            union.add(triple)
    return union.serialize(format=normalized)
