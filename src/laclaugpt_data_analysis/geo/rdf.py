"""GeoSPARQL and OWL-Time export, so a map is also a set of statements.

The value of writing this as RDF is not interoperability for its own sake. It is that a reviewer can see, in
one graph, that a coordinate has a CRS, that an event has an *interval* rather than a point, that an edge has a
direction, and that a relation with no geometry is annotated as schematic. Those are exactly the distinctions a
picture loses.

The vocabulary is deliberately small: ``geo:Feature``/``geo:hasGeometry``/``geo:asWKT`` with the CRS stated both
in the WKT literal and as a literal property, OWL-Time for instants and intervals, and a project namespace for
the few predicates GeoSPARQL and OWL-Time do not have (location role, precision, review status, sensitivity,
whether an edge is schematic). Provenance is ``prov:wasDerivedFrom`` pointing at the source URL; the review
workflow is not encoded here, because a review state is not a provenance statement.
"""

from __future__ import annotations

import json
from typing import Any

from .models import (
    Geometry,
    SpatialDataset,
    SpatialEdge,
    SpatialEvent,
    SpatialFeature,
    SpatialNode,
    TemporalExtent,
)

GEO = "http://www.opengis.net/ont/geosparql#"
TIME = "http://www.w3.org/2006/time#"
PROV = "http://www.w3.org/ns/prov#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
XSD = "http://www.w3.org/2001/XMLSchema#"

#: GeoSPARQL 1.1 states the CRS as a URI prefix inside the WKT literal.
_CRS_URI = {
    "EPSG:4326": "http://www.opengis.net/def/crs/EPSG/0/4326",
    "EPSG:3067": "http://www.opengis.net/def/crs/EPSG/0/3067",
    "EPSG:4258": "http://www.opengis.net/def/crs/EPSG/0/4258",
}


class MissingRDFDependency(RuntimeError):
    """rdflib is not installed."""


def _rdflib() -> Any:
    try:
        import rdflib

        return rdflib
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise MissingRDFDependency("rdflib is not installed; pip install -e '.[rdf]'") from error


def _iri(base: str, *parts: str) -> str:
    from urllib.parse import quote

    return base.rstrip("/") + "/" + "/".join(quote(part, safe="") for part in parts)


def dataset_to_graph(dataset: SpatialDataset, *, base_uri: str) -> Any:
    """Serialise one dataset as GeoSPARQL + OWL-Time triples."""
    _rdflib()  # the dependency guard, before any rdflib import
    from rdflib import Graph, Literal, Namespace, URIRef

    graph = Graph()
    graph.bind("geo", Namespace(GEO))
    graph.bind("time", Namespace(TIME))
    graph.bind("prov", Namespace(PROV))
    project = Namespace(_iri(base_uri, "vocab") + "#")
    graph.bind("sdma", project)

    def literal(value: Any, datatype: str | None = None) -> Any:
        return Literal(value, datatype=URIRef(datatype) if datatype else None)

    for feature in dataset.features:
        subject = URIRef(_iri(base_uri, "feature", feature.feature_id))
        graph.add((subject, URIRef(RDF + "type"), URIRef(GEO + "Feature")))
        graph.add((subject, URIRef(RDFS + "label"), literal(feature.label)))
        graph.add((subject, project.locationRole, literal(feature.role)))
        graph.add((subject, project.precision, literal(feature.precision)))
        graph.add((subject, project.reviewStatus, literal(feature.review_status)))
        graph.add((subject, project.sensitivity, literal(feature.sensitivity)))
        for evidence_id in feature.evidence:
            graph.add((subject, project.evidence, literal(evidence_id)))
        if feature.source_url:
            graph.add((subject, URIRef(PROV + "wasDerivedFrom"), URIRef(feature.source_url)))
        if feature.geometry is not None:
            node = URIRef(_iri(base_uri, "geometry", feature.feature_id))
            graph.add((subject, URIRef(GEO + "hasGeometry"), node))
            graph.add((node, URIRef(RDF + "type"), URIRef(GEO + "Geometry")))
            graph.add((node, URIRef(GEO + "asWKT"), _wkt_literal(feature.geometry)))
            graph.add((node, project.crs, literal(feature.geometry.crs)))
        for candidate in feature.candidates:
            # Alternatives are part of the record: an unmapped ambiguity is evidence, not noise.
            graph.add(
                (
                    subject,
                    project.candidate,
                    literal(
                        json.dumps(
                            {
                                "label": candidate.label,
                                "lon": candidate.lon,
                                "lat": candidate.lat,
                                "provider": candidate.provider,
                                "precision": candidate.precision,
                            },
                            ensure_ascii=False,
                            sort_keys=True,
                        )
                    ),
                )
            )

    for event in dataset.events:
        subject = URIRef(_iri(base_uri, "event", event.event_id))
        graph.add((subject, URIRef(RDF + "type"), URIRef(project + "SpatialEvent")))
        graph.add((subject, URIRef(RDFS + "label"), literal(event.label)))
        graph.add((subject, project.reviewStatus, literal(event.review_status)))
        graph.add((subject, project.sensitivity, literal(event.sensitivity)))
        for evidence_id in event.evidence:
            graph.add((subject, project.evidence, literal(evidence_id)))
        if event.source_url:
            graph.add((subject, URIRef(PROV + "wasDerivedFrom"), URIRef(event.source_url)))
        if event.location_id:
            graph.add(
                (subject, project.atLocation, URIRef(_iri(base_uri, "feature", event.location_id)))
            )
        _add_temporal(graph, subject, event, base_uri, project)

    for edge in dataset.edges:
        subject = URIRef(_iri(base_uri, "relation", edge.edge_id))
        graph.add((subject, URIRef(RDF + "type"), URIRef(project + "Relation")))
        graph.add((subject, project.source, URIRef(_iri(base_uri, "node", edge.source))))
        graph.add((subject, project.target, URIRef(_iri(base_uri, "node", edge.target))))
        graph.add((subject, project.relationType, literal(edge.relation)))
        graph.add((subject, project.directed, literal(edge.directed, XSD + "boolean")))
        graph.add((subject, project.schematic, literal(edge.is_schematic, XSD + "boolean")))
        graph.add((subject, project.sensitivity, literal(edge.sensitivity)))
        for evidence_id in edge.evidence:
            graph.add((subject, project.evidence, literal(evidence_id)))
        if edge.geometry is not None:
            node = URIRef(_iri(base_uri, "geometry", edge.edge_id))
            graph.add((subject, URIRef(GEO + "hasGeometry"), node))
            graph.add((node, URIRef(RDF + "type"), URIRef(GEO + "Geometry")))
            graph.add((node, URIRef(GEO + "asWKT"), _wkt_literal(edge.geometry)))
            graph.add((node, project.crs, literal(edge.geometry.crs)))

    for item in dataset.nodes:
        subject = URIRef(_iri(base_uri, "node", item.node_id))
        graph.add((subject, URIRef(RDF + "type"), URIRef(project + "GraphNode")))
        graph.add((subject, project.nodeKind, literal(item.kind)))
        if item.label:
            graph.add((subject, URIRef(RDFS + "label"), literal(item.label)))
        if item.feature_id:
            graph.add(
                (subject, project.hasFeature, URIRef(_iri(base_uri, "feature", item.feature_id)))
            )
    # The dataset's own identity, so a reader can tell two projects' exports apart without the folder name.
    graph.add((URIRef(base_uri), project.project_id, literal(dataset.project_id)))
    for key, value in dataset.metadata.items():
        graph.add((URIRef(base_uri), project[key], literal(value)))
    return graph


def _wkt_literal(geometry: Geometry) -> Any:
    from rdflib import Literal, URIRef

    prefix = _CRS_URI.get(
        geometry.crs, f"http://www.opengis.net/def/crs/EPSG/0/{geometry.crs.split(':')[1]}"
    )
    return Literal(f"<{prefix}> {geometry.wkt}", datatype=URIRef(GEO + "wktLiteral"))


def _add_temporal(
    graph: Any,
    subject: Any,
    event: SpatialEvent,
    base_uri: str,
    project: Any,
) -> None:
    from rdflib import Literal, URIRef

    temporal = event.temporal
    graph.add((subject, project.temporalKind, Literal(temporal.kind)))
    graph.add((subject, project.datePrecision, Literal(temporal.precision)))
    if temporal.original_text:
        graph.add((subject, project.dateText, Literal(temporal.original_text)))
    if temporal.timezone:
        graph.add((subject, project.timezone, Literal(temporal.timezone)))
    if temporal.kind == "unknown" or temporal.start is None:
        return
    moment = URIRef(_iri(base_uri, "time", event.event_id))
    if temporal.kind == "instant":
        graph.add((subject, URIRef(TIME + "hasTime"), moment))
        graph.add((moment, URIRef(RDF + "type"), URIRef(TIME + "Instant")))
        graph.add(
            (moment, URIRef(TIME + "inXSDDateTimeStamp"), Literal(temporal.start.isoformat()))
        )
        return
    graph.add((subject, URIRef(TIME + "hasTime"), moment))
    graph.add((moment, URIRef(RDF + "type"), URIRef(TIME + "Interval")))
    beginning = URIRef(_iri(base_uri, "time", event.event_id, "begin"))
    graph.add((moment, URIRef(TIME + "hasBeginning"), beginning))
    graph.add((beginning, URIRef(RDF + "type"), URIRef(TIME + "Instant")))
    graph.add((beginning, URIRef(TIME + "inXSDDateTime"), Literal(temporal.start.isoformat())))
    if temporal.end is None:
        # Ongoing: a beginning and no end. Omitting the end is the statement.
        return
    end = URIRef(_iri(base_uri, "time", event.event_id, "end"))
    graph.add((moment, URIRef(TIME + "hasEnd"), end))
    graph.add((end, URIRef(RDF + "type"), URIRef(TIME + "Instant")))
    graph.add((end, URIRef(TIME + "inXSDDateTime"), Literal(temporal.end.isoformat())))


def dataset_from_graph(graph: Any, *, base_uri: str) -> SpatialDataset:
    """Read back what ``dataset_to_graph`` wrote, so a round trip can be compared rather than assumed.

    This is a deliberately narrow reader for this package's own profile, not a general GeoSPARQL parser.
    """
    from rdflib import Literal, Namespace, URIRef
    from rdflib.namespace import RDF as RDFNS
    from rdflib.namespace import RDFS as RDFSNS

    project = Namespace(_iri(base_uri, "vocab") + "#")
    geo = Namespace(GEO)
    time_ns = Namespace(TIME)
    dataset_id = list(graph.subjects(project.project_id, None))
    project_id = ""
    for subject in dataset_id:
        value = graph.value(subject, project.project_id)
        project_id = str(value) if value is not None else ""

    def text(subject: Any, predicate: Any) -> str:
        value = graph.value(subject, predicate)
        return str(value) if value is not None else ""

    features: list[SpatialFeature] = []
    for subject in graph.subjects(RDFNS.type, geo.Feature):
        geometry = None
        geometry_node = graph.value(subject, geo.hasGeometry)
        if geometry_node is not None:
            wkt = str(graph.value(geometry_node, geo.asWKT))
            crs = text(geometry_node, project.crs) or "EPSG:4326"
            body = wkt.split("> ", 1)[-1] if wkt.startswith("<") else wkt
            geometry = Geometry(
                wkt=body, crs=crs, geometry_type=body.split("(", 1)[0].strip().split()[0]
            )
        features.append(
            SpatialFeature(
                feature_id=_last(wkt_uri=str(subject)),
                label=text(subject, RDFSNS.label),
                role=text(subject, project.locationRole) or "mention",
                geometry=geometry,
                precision=text(subject, project.precision) or "unknown",
                review_status=text(subject, project.reviewStatus) or "proposed",
                sensitivity=text(subject, project.sensitivity) or "public",
                evidence=[str(value) for value in graph.objects(subject, project.evidence)],
                source_url=str(graph.value(subject, URIRef(PROV + "wasDerivedFrom")) or "") or None,
            )
        )

    events: list[SpatialEvent] = []
    for subject in graph.subjects(RDFNS.type, project.SpatialEvent):
        location = graph.value(subject, project.atLocation)
        events.append(
            SpatialEvent(
                event_id=_last(wkt_uri=str(subject)),
                label=text(subject, RDFSNS.label),
                temporal=_temporal_from_graph(graph, subject, project, time_ns, Literal),
                location_id=_last(wkt_uri=str(location)) if location is not None else None,
                review_status=text(subject, project.reviewStatus) or "proposed",
                sensitivity=text(subject, project.sensitivity) or "public",
                evidence=[str(value) for value in graph.objects(subject, project.evidence)],
            )
        )

    edges: list[SpatialEdge] = []
    for subject in graph.subjects(RDFNS.type, project.Relation):
        geometry = None
        geometry_node = graph.value(subject, geo.hasGeometry)
        if geometry_node is not None:
            wkt = str(graph.value(geometry_node, geo.asWKT))
            body = wkt.split("> ", 1)[-1] if wkt.startswith("<") else wkt
            geometry = Geometry(
                wkt=body,
                crs=text(geometry_node, project.crs) or "EPSG:4326",
                geometry_type=body.split("(", 1)[0].strip().split()[0],
            )
        edges.append(
            SpatialEdge(
                edge_id=_last(wkt_uri=str(subject)),
                source=_last(wkt_uri=str(graph.value(subject, project.source))),
                target=_last(wkt_uri=str(graph.value(subject, project.target))),
                relation=text(subject, project.relationType),
                directed=bool(graph.value(subject, project.directed).toPython()),
                geometry=geometry,
                sensitivity=text(subject, project.sensitivity) or "public",
                evidence=[str(value) for value in graph.objects(subject, project.evidence)],
            )
        )

    nodes = [
        SpatialNode(
            node_id=_last(wkt_uri=str(subject)),
            kind=text(subject, project.nodeKind) or "other",
            label=text(subject, RDFSNS.label),
            feature_id=(
                _last(wkt_uri=str(feature))
                if (feature := graph.value(subject, project.hasFeature)) is not None
                else None
            ),
        )
        for subject in graph.subjects(RDFNS.type, project.GraphNode)
    ]

    return SpatialDataset(
        project_id=project_id or "unknown",
        nodes=nodes,
        features=features,
        events=events,
        edges=edges,
    )


def _temporal_from_graph(
    graph: Any, subject: Any, project: Any, time_ns: Any, literal: Any
) -> TemporalExtent:
    from rdflib import RDF as RDFNS

    kind = str(graph.value(subject, project.temporalKind) or "unknown")
    precision = str(graph.value(subject, project.datePrecision) or "unknown")
    original_text = str(graph.value(subject, project.dateText) or "")
    if kind == "unknown":
        return TemporalExtent(kind="unknown", precision=precision, original_text=original_text)
    moment = graph.value(subject, time_ns.hasTime)
    start = end = None
    if moment is not None and (moment, RDFNS.type, time_ns.Instant) in graph:
        start = _parse(str(graph.value(moment, time_ns.inXSDDateTimeStamp)))
    elif moment is not None:
        beginning = graph.value(moment, time_ns.hasBeginning)
        closing = graph.value(moment, time_ns.hasEnd)
        if beginning is not None:
            start = _parse(str(graph.value(beginning, time_ns.inXSDDateTime)))
        if closing is not None:
            end = _parse(str(graph.value(closing, time_ns.inXSDDateTime)))
    return TemporalExtent(
        kind=kind, start=start, end=end, precision=precision, original_text=original_text
    )


def _parse(value: str) -> Any:
    from datetime import datetime

    try:
        return datetime.fromisoformat(value)
    except ValueError:  # pragma: no cover - malformed literal from outside this writer
        return None


def _last(wkt_uri: str) -> str:
    from urllib.parse import unquote

    return unquote(wkt_uri.rstrip("/").rsplit("/", 1)[-1])


__all__ = ["MissingRDFDependency", "dataset_from_graph", "dataset_to_graph"]
