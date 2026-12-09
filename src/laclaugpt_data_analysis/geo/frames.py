"""GeoPandas adapters: explicit CRS, exchange in WGS84, and a lossless round trip.

GeoPandas is optional here for the same reason spaCy is optional in the mention layer: the models must be
testable and usable as records without the library, and a machine without the ``geo`` extra must not lose the
contract. Every function that needs it raises ``MissingGeoDependency`` with the install hint instead of
importing at module scope.

Two rules are not stylistic. A frame that will be measured in metres is projected explicitly — a distance
computed in degrees is a number without a unit. And a round trip (GeoDataFrame → GeoPackage → GeoDataFrame)
must return the same WKT and the same CRS code, because an export that quietly reprojects is a result that
cannot be reproduced.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import CRS_WGS84, SpatialDataset


class MissingGeoDependency(RuntimeError):
    """GeoPandas/shapely/pyproj are not installed in this environment."""


def _require(module: str, hint: str = "pip install -e '.[geo]'") -> Any:
    try:
        import importlib

        return importlib.import_module(module)
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise MissingGeoDependency(f"{module} is not installed; {hint}") from error


def _wkt_to_shape(wkt: str) -> Any:
    shapely = _require("shapely")
    from_wkt = getattr(shapely, "from_wkt", None)
    if from_wkt is not None:
        return from_wkt(wkt)
    return shapely.wkt.loads(wkt)


def suggest_metric_crs(lon: float, lat: float) -> str:
    """A UTM zone code for measuring metres, derived from the coordinate rather than guessed per study.

    UTM is a defensible default when the study has no national grid. A Finnish study sets ``EPSG:3067``
    explicitly in its settings, because that is the grid its sources use.
    """
    zone = int((lon + 180.0) // 6.0) + 1
    return f"EPSG:{32600 + zone}" if lat >= 0 else f"EPSG:{32700 + zone}"


def feature_records(
    dataset: SpatialDataset, *, include_restricted: bool = True
) -> list[dict[str, Any]]:
    """Flatten features to dictionary records, keeping the evidence and the sensitivity flag."""
    records: list[dict[str, Any]] = []
    for feature in dataset.features:
        if not include_restricted and feature.sensitivity == "restricted":
            continue
        records.append(
            {
                "feature_id": feature.feature_id,
                "label": feature.label,
                "role": feature.role,
                "precision": feature.precision,
                "review_status": feature.review_status,
                "sensitivity": feature.sensitivity,
                "provider": feature.provider or "",
                "provider_version": feature.provider_version or "",
                "source_url": feature.source_url or "",
                "evidence": " ".join(feature.evidence),
                "wkt": feature.geometry.wkt if feature.geometry else "",
                "crs": feature.geometry.crs if feature.geometry else "",
                "candidates": len(feature.candidates),
            }
        )
    return records


def edge_records(dataset: SpatialDataset) -> list[dict[str, Any]]:
    """Edges as records, with ``schematic`` exposing the edges that must not be drawn as routes."""
    return [
        {
            "edge_id": edge.edge_id,
            "source": edge.source,
            "target": edge.target,
            "relation": edge.relation,
            "directed": edge.directed,
            "schematic": edge.is_schematic,
            "sensitivity": edge.sensitivity,
            "evidence": " ".join(edge.evidence),
            "wkt": edge.geometry.wkt if edge.geometry else "",
            "crs": edge.geometry.crs if edge.geometry else "",
        }
        for edge in dataset.edges
    ]


def to_geodataframe(
    records: list[dict[str, Any]],
    *,
    crs: str = CRS_WGS84,
    geometry_column: str = "wkt",
) -> Any:
    """Build a GeoDataFrame from records that carry a WKT column; records without geometry are kept as nulls.

    Keeping the unlocated rows matters: a join or a count must be able to see that a node exists and has no
    coordinate, rather than the row disappearing and the corpus looking smaller than it is.
    """
    geopandas = _require("geopandas")
    pandas = _require("pandas")
    shapes = [
        _wkt_to_shape(record[geometry_column]) if record.get(geometry_column) else None
        for record in records
    ]
    frame = pandas.DataFrame(
        [{k: v for k, v in record.items() if k != geometry_column} for record in records]
    )
    return geopandas.GeoDataFrame(frame, geometry=shapes, crs=crs)


def project(frame: Any, crs: str) -> Any:
    """Reproject explicitly. The return is a new frame; the caller's CRS is never changed in place."""
    if not str(crs).upper().startswith("EPSG:"):
        raise ValueError("project with an explicit EPSG code")
    return frame.to_crs(crs)


def require_projected(frame: Any) -> Any:
    """Guard for distance and area: refuse a geographic CRS instead of returning degrees."""
    if frame.crs is None:
        raise ValueError(
            "the frame has no CRS; a distance without a CRS is a number without a unit"
        )
    if frame.crs.is_geographic:
        raise ValueError(
            f"{frame.crs.to_string()} is geographic; project to a metric CRS before measuring distance"
        )
    return frame


def export_geojson(frame: Any, path: str | Path, *, driver: str = "GeoJSON") -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_file(destination, driver=driver)
    return destination


def write_geopackage(frame: Any, path: str | Path, *, layer: str) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_file(destination, layer=layer, driver="GPKG")
    return destination


def read_geopackage(path: str | Path, *, layer: str | None = None) -> Any:
    geopandas = _require("geopandas")
    return geopandas.read_file(path, layer=layer)


def round_trip(frame: Any, path: str | Path, *, layer: str) -> tuple[Any, dict[str, bool]]:
    """Write a GeoPackage and read it back, reporting whether WKT and CRS survived.

    Returning the comparison rather than asserting inside the writer lets a test state what it expects and a
    caller record the outcome in a manifest. A silent failure here would make every downstream measurement
    unfalsifiable.
    """
    write_geopackage(frame, path, layer=layer)
    back = read_geopackage(path, layer=layer)
    same_crs = str(frame.crs) == str(back.crs)
    same_geometry = [getattr(geom, "wkt", None) for geom in frame.geometry] == [
        getattr(geom, "wkt", None) for geom in back.geometry
    ]
    return back, {"crs_preserved": same_crs, "wkt_preserved": same_geometry}


__all__ = [
    "MissingGeoDependency",
    "edge_records",
    "export_geojson",
    "feature_records",
    "project",
    "read_geopackage",
    "require_projected",
    "round_trip",
    "suggest_metric_crs",
    "to_geodataframe",
    "write_geopackage",
]
