"""Reusable geographical infrastructure for Stage 3 (#843): disabled by default, evidence first.

The package projects selected locations of a discursive-material knot onto a map. It is *infrastructure*: it
geocodes nothing unless asked and permitted, it computes no substantive statistic, and it refuses to turn a
shared coordinate into a social relation. The theory stays in
``analytical_strategies/spatial_discursive_material_analysis/README.md``; this package is the part a reader can
run and a reviewer can check.

Modules and their optional libraries::

    models       the contract (pydantic only)
    settings     two independent switches, remote geocoding off by default
    geocoding    geopy adapter, offline gazetteer, SQLite cache, abstention
    mentions     Stage 0 GPE/LOC/FAC spans -> evidenced roles -> canonical ids
    frames       GeoPandas: explicit CRS, GeoJSON/GeoPackage round trip
    rdf          GeoSPARQL + OWL-Time export and read-back (rdflib)
    weights      PySAL weights and a Moran's I smoke test (libpysal, esda)
    osm          a street-network adapter that stays an infrastructure layer (networkx, osmnx)
    qgis         read-only GeoPackage catalogue over SQLite
    folium_map   the coordinate layer of a dashboard; draws, computes nothing

Nothing here is imported by the default pipeline, and no module in this package imports a TOMI-LOCKED core.
"""

from __future__ import annotations

from .models import (
    CRS_WGS84,
    Geometry,
    LocationCandidate,
    SpatialDataset,
    SpatialEdge,
    SpatialEvent,
    SpatialFeature,
    SpatialNode,
    TemporalExtent,
)
from .settings import SpatialSettings

__all__ = [
    "CRS_WGS84",
    "Geometry",
    "LocationCandidate",
    "SpatialDataset",
    "SpatialEdge",
    "SpatialEvent",
    "SpatialFeature",
    "SpatialNode",
    "SpatialSettings",
    "TemporalExtent",
]
