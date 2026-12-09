"""Spatial features, events and edges: a projection of an assemblage graph, not its ontology.

The issue that introduces this package (#843) makes one separation first, and every model here follows it:
**a map is an analytical representation of selected locations, not the social relation itself.** Two entities
that share a coordinate are co-located; they are not thereby articulated, and an edge drawn between them is a
statement the researcher makes and defends, never an inference the geometry makes for us.

Three further rules shape the types.

*Unresolved stays unresolved.* A known place whose coordinates are not established is a feature with
``geometry=None`` and ``precision="unknown"``, carrying the reason in ``notes``. Guessing a coordinate is the
one defect a reader cannot detect afterwards, so a feature that has a geometry must also have evidence.

*Persistent is not immutable.* A feature may carry ``valid_from``/``valid_to`` and an event carries a
``TemporalExtent`` whose kind distinguishes an instant, a bounded interval, an open-ended ongoing process and an
unknown date. Publication date is never substituted for event date.

*Restricted material is marked, not filtered silently.* ``sensitivity`` travels with the record, and the
display layer drops restricted features from public maps while keeping them in the dataset.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

#: Exchange CRS for every coordinate that leaves this package. Storage may use another CRS; WGS84 is what an
#: external reader or a GeoSPARQL consumer expects, and what GeoJSON defines.
CRS_WGS84 = "EPSG:4326"

LocationRole = Literal[
    "mention",
    "event_location",
    "headquarters",
    "publication_location",
    "territory_discussed",
    "other",
]

LocationPrecision = Literal["exact", "street", "locality", "region", "country", "coarse", "unknown"]

ReviewStatus = Literal["proposed", "approved", "rejected", "abstained"]

Sensitivity = Literal["public", "restricted"]

GeometryType = Literal[
    "Point",
    "MultiPoint",
    "LineString",
    "MultiLineString",
    "Polygon",
    "MultiPolygon",
    "GeometryCollection",
]

TemporalKind = Literal["instant", "interval", "ongoing", "unknown"]

TemporalPrecision = Literal["second", "hour", "day", "month", "year", "unknown"]

#: WKT and GeoPandas disagree on capitalisation ("POINT" vs "Point"). One canonical spelling is accepted on the
#: way in, so a value read back from RDF or from shapely is the same object as one written by hand.
_CANONICAL_GEOMETRY_TYPE = {
    "POINT": "Point",
    "MULTIPOINT": "MultiPoint",
    "LINESTRING": "LineString",
    "MULTILINESTRING": "MultiLineString",
    "POLYGON": "Polygon",
    "MULTIPOLYGON": "MultiPolygon",
    "GEOMETRYCOLLECTION": "GeometryCollection",
}


class Geometry(BaseModel):
    """A WKT geometry with the CRS it is expressed in.

    WKT rather than a shapely object keeps the contract readable and serialisable without a heavy dependency;
    ``frames`` converts to GeoPandas only when that library is asked for.
    """

    wkt: str
    crs: str = CRS_WGS84
    geometry_type: GeometryType

    @field_validator("wkt")
    @classmethod
    def _well_formed(cls, value: str) -> str:
        text = value.strip()
        if not text or "(" not in text:
            raise ValueError("a geometry needs a WKT body")
        return value

    @field_validator("geometry_type", mode="before")
    @classmethod
    def _canonical_type(cls, value: object) -> str:
        text = str(value).strip().upper().replace(" ", "")
        if text in {"POINTZ", "POINTM", "POINTZM"}:
            text = "POINT"
        canonical = _CANONICAL_GEOMETRY_TYPE.get(text)
        if canonical is None:
            raise ValueError(f"unknown geometry type {value!r}")
        return canonical

    @field_validator("crs")
    @classmethod
    def _crs_is_a_code(cls, value: str) -> str:
        text = value.strip().upper()
        if not text.startswith("EPSG:") or not text[5:].isdigit():
            raise ValueError("an explicit EPSG code is required, not a descriptive CRS name")
        return text

    @model_validator(mode="after")
    def _type_matches_wkt(self) -> Geometry:
        head = self.wkt.strip().split("(", 1)[0].strip().split()
        if not head or head[0].upper() != self.geometry_type.upper():
            raise ValueError(
                f"geometry_type {self.geometry_type!r} does not match WKT {self.wkt[:24]!r}"
            )
        return self

    @property
    def is_geographic(self) -> bool:
        return self.crs in {CRS_WGS84, "EPSG:4258", "EPSG:4269"}


class LocationCandidate(BaseModel):
    """One possible coordinate for an ambiguous name, kept as an alternative rather than resolved away.

    A gazetteer that returns Helsinki, Finland and Helsinki, Illinois has not answered the question. Both
    candidates are retained with the provider that offered them, and the feature keeps no geometry until a
    reviewer decides.
    """

    lon: float
    lat: float
    label: str = ""
    precision: LocationPrecision = "unknown"
    provider: str = ""
    provider_version: str = ""
    score: float | None = None
    reason: str = ""

    @field_validator("lon")
    @classmethod
    def _lon_range(cls, value: float) -> float:
        if not -180.0 <= value <= 180.0:
            raise ValueError("longitude outside [-180, 180]")
        return value

    @field_validator("lat")
    @classmethod
    def _lat_range(cls, value: float) -> float:
        if not -90.0 <= value <= 90.0:
            raise ValueError("latitude outside [-90, 90]")
        return value


class SpatialFeature(BaseModel):
    """A persistent spatial feature: a place, an institution's seat, a territory, a data centre.

    ``feature_id`` is a canonical identifier from the entity-resolution layer (umbrella #273), not a name, so
    the same place reached from two languages keeps one identity and one geometry.
    """

    feature_id: str
    label: str
    role: LocationRole = "mention"
    geometry: Geometry | None = None
    precision: LocationPrecision = "unknown"
    review_status: ReviewStatus = "proposed"
    sensitivity: Sensitivity = "public"
    evidence: list[str] = Field(default_factory=list)
    source_url: str | None = None
    candidates: list[LocationCandidate] = Field(default_factory=list)
    provider: str | None = None
    provider_version: str | None = None
    retrieved_at: datetime | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator("feature_id", "label")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a feature needs an identifier and a label")
        return value

    @model_validator(mode="after")
    def _coordinate_needs_evidence(self) -> SpatialFeature:
        if self.geometry is not None:
            if self.precision == "unknown":
                raise ValueError(
                    f"{self.feature_id}: a located feature needs an explicit precision, not 'unknown'"
                )
            if not self.evidence:
                raise ValueError(
                    f"{self.feature_id}: a coordinate without evidence is a guess; record the evidence "
                    "or leave the feature unresolved"
                )
        elif self.precision != "unknown":
            raise ValueError(f"{self.feature_id}: an unresolved feature cannot claim a precision")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError(f"{self.feature_id}: valid_to precedes valid_from")
        return self

    @property
    def is_located(self) -> bool:
        return self.geometry is not None


class TemporalExtent(BaseModel):
    """OWL-Time-shaped extent: what kind of time is this, and how precisely is it known?

    An ongoing process has a beginning and no end; an unknown date has neither and must not be replaced by the
    document's publication date. ``original_text`` keeps the wording the date was read from, because
    "since 2019" and "2019" are different claims.
    """

    kind: TemporalKind
    start: datetime | None = None
    end: datetime | None = None
    precision: TemporalPrecision = "unknown"
    timezone: str | None = None
    original_text: str = ""

    @model_validator(mode="after")
    def _shape(self) -> TemporalExtent:
        if self.kind == "unknown":
            if self.start is not None or self.end is not None:
                raise ValueError("an unknown date must not carry a start or an end")
            return self
        if self.start is None:
            raise ValueError(f"a {self.kind} date needs at least a start")
        if self.kind == "instant" and self.end is not None and self.end != self.start:
            raise ValueError("an instant has one moment; use an interval for a duration")
        if self.kind == "ongoing" and self.end is not None:
            raise ValueError("an ongoing process has no end date; close the interval instead")
        if self.end is not None and self.end < self.start:
            raise ValueError("the end of an interval precedes its start")
        if self.timezone and self.start.tzinfo is None:
            raise ValueError("a timezone was given but the start is naive; make it aware")
        return self

    @property
    def is_open_ended(self) -> bool:
        return self.kind == "ongoing"


class SpatialEvent(BaseModel):
    """An event with a location that may be unknown, and a time that may be a period."""

    event_id: str
    label: str
    temporal: TemporalExtent
    location_id: str | None = None
    review_status: ReviewStatus = "proposed"
    sensitivity: Sensitivity = "public"
    evidence: list[str] = Field(default_factory=list)
    source_url: str | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator("event_id", "label")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("an event needs an identifier and a label")
        return value

    @property
    def is_mapped(self) -> bool:
        return self.location_id is not None


class SpatialEdge(BaseModel):
    """A typed relation between two canonical nodes, with an optional physical geometry.

    ``directed`` and the multigraph rule are inherited from the analytical graph contract: two edges between
    the same endpoints in opposite directions are two relations, and parallel edges stay distinct. An edge
    without a geometry is ``schematic`` — drawn as an explicit connection, never as a route, because the corpus
    does not establish that a cable, road or flight path exists.
    """

    edge_id: str
    source: str
    target: str
    relation: str
    directed: bool = True
    geometry: Geometry | None = None
    temporal: TemporalExtent | None = None
    sensitivity: Sensitivity = "public"
    evidence: list[str] = Field(default_factory=list)
    source_url: str | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator("edge_id", "source", "target", "relation")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("an edge needs an id, two endpoints and a relation type")
        return value

    @field_validator("geometry")
    @classmethod
    def _edge_geometry_is_linear(cls, value: Geometry | None) -> Geometry | None:
        if value is not None and value.geometry_type not in {
            "LineString",
            "MultiLineString",
            "GeometryCollection",
        }:
            raise ValueError("an edge geometry is a line, never a point or an area")
        return value

    @property
    def is_schematic(self) -> bool:
        return self.geometry is None


class SpatialNode(BaseModel):
    """A graph node: an actor, institution, location, event or other canonical entity.

    A node without a geometry is *kept* in the graph and reported as unmapped. Dropping it would make the graph
    look complete where the corpus is silent.
    """

    node_id: str
    kind: Literal["location", "event", "actor", "institution", "other"]
    label: str = ""
    feature_id: str | None = None
    evidence: list[str] = Field(default_factory=list)

    @field_validator("node_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a node needs a canonical identifier")
        return value


class SpatialDataset(BaseModel):
    """Features, events, edges and nodes for one project, with the checks a reviewer needs.

    The class refuses dangling references, as ``AnalyticalGraph`` does: an edge to a node nobody declared is a
    defect, not an interesting absence. An absent *geometry*, by contrast, is a documented limitation and is
    reported rather than raised.
    """

    project_id: str
    nodes: list[SpatialNode] = Field(default_factory=list)
    features: list[SpatialFeature] = Field(default_factory=list)
    events: list[SpatialEvent] = Field(default_factory=list)
    edges: list[SpatialEdge] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("project_id")
    @classmethod
    def _project_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a dataset belongs to exactly one project")
        return value

    def feature(self, feature_id: str) -> SpatialFeature | None:
        return next((item for item in self.features if item.feature_id == feature_id), None)

    def validate_references(self) -> None:
        """Every edge endpoint and every event location must name a declared node."""
        node_ids = {node.node_id for node in self.nodes}
        dangling = sorted(
            {
                ref
                for edge in self.edges
                for ref in (edge.source, edge.target)
                if ref not in node_ids
            }
        )
        if dangling:
            raise ValueError(f"edges reference undeclared nodes: {dangling}")
        known_features = {feature.feature_id for feature in self.features}
        bad = sorted(
            {
                node.feature_id
                for node in self.nodes
                if node.feature_id is not None and node.feature_id not in known_features
            }
        )
        if bad:
            raise ValueError(f"nodes reference undeclared features: {bad}")
        unknown_events = sorted(
            {
                event.location_id
                for event in self.events
                if event.location_id is not None and event.location_id not in known_features
            }
        )
        if unknown_events:
            raise ValueError(f"events reference undeclared features: {unknown_events}")

    def mapped_features(self, *, include_restricted: bool = True) -> list[SpatialFeature]:
        return [
            feature
            for feature in self.features
            if feature.is_located and (include_restricted or feature.sensitivity == "public")
        ]

    def unmapped_nodes(self) -> list[SpatialNode]:
        located = {feature.feature_id for feature in self.mapped_features()}
        return [node for node in self.nodes if node.feature_id not in located]

    def missing_location_report(self) -> dict[str, int | list[str]]:
        """The counts a map must display instead of silently under-drawing.

        Without this, a sparse map reads as a quiet world rather than an incomplete corpus — the sampling-bias
        error the method note warns about.
        """
        mapped = [feature for feature in self.features if feature.is_located]
        unmapped_nodes = self.unmapped_nodes()
        return {
            "features_total": len(self.features),
            "features_located": len(mapped),
            "features_unlocated": len(self.features) - len(mapped),
            "features_restricted": sum(
                1 for feature in self.features if feature.sensitivity == "restricted"
            ),
            "nodes_total": len(self.nodes),
            "nodes_unmapped": len(unmapped_nodes),
            "unmapped_node_ids": sorted(node.node_id for node in unmapped_nodes),
            "events_total": len(self.events),
            "events_without_location": sum(1 for event in self.events if not event.is_mapped),
            "events_undated": sum(1 for event in self.events if event.temporal.kind == "unknown"),
            "edges_total": len(self.edges),
            "edges_schematic": sum(1 for edge in self.edges if edge.is_schematic),
        }


__all__ = [
    "CRS_WGS84",
    "Geometry",
    "GeometryType",
    "LocationCandidate",
    "LocationPrecision",
    "LocationRole",
    "ReviewStatus",
    "Sensitivity",
    "SpatialDataset",
    "SpatialEdge",
    "SpatialEvent",
    "SpatialFeature",
    "SpatialNode",
    "TemporalExtent",
    "TemporalKind",
    "TemporalPrecision",
]
