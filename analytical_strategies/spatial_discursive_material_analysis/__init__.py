"""Spatial Discursive-Material Analysis: geographic infrastructure for an assemblage projection (issue #843).

Optional strategy. It contributes a spatial layer to an existing analysis — locations, events and
edges with evidence, precision and review status — and asserts nothing about what a map means. A
projection is not an ontology, and co-location is not articulation.
"""

from .spatial_discursive_material_analysis import (
    EdgeKind,
    Event,
    Geocoder,
    GeocodeResult,
    GeocodeStatus,
    GeocodingPolicy,
    Geometry,
    LocationFeature,
    LocationRole,
    Precision,
    ReviewStatus,
    SpatialEdge,
    SpatialRecord,
    TemporalPrecision,
    dump_geojson,
    haversine_km,
    to_geodataframe,
)

__all__ = [
    "EdgeKind",
    "Event",
    "GeocodeResult",
    "GeocodeStatus",
    "Geocoder",
    "GeocodingPolicy",
    "Geometry",
    "LocationFeature",
    "LocationRole",
    "Precision",
    "ReviewStatus",
    "SpatialEdge",
    "SpatialRecord",
    "TemporalPrecision",
    "dump_geojson",
    "haversine_km",
    "to_geodataframe",
]
