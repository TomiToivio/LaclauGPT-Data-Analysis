"""OSMnx adapter: an infrastructure layer with its own provenance, not the assemblage graph.

A street network answers "what is physically connected here". It does not answer "who is articulated with
whom", and the two graphs must not become one by accident. This adapter therefore emits edges whose relation
type says what they are (``street_segment`` by default), whose evidence list is empty because the corpus did not
assert them, and whose provenance stays on the calling layer.

Two details from the graph contract are preserved exactly. Parallel edges stay distinct — a multigraph with two
carriageways is two edges, not one — and direction is taken from the graph rather than assumed.

The street layer is optional: ``osmnx`` is imported only if a caller asks for it, and an offline GraphML file or
a synthetic ``networkx.MultiDiGraph`` is enough for tests and for a machine with no network.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import Geometry, SpatialEdge


class MissingOSMDependency(RuntimeError):
    """networkx (or osmnx, when downloading) is not installed."""


def _networkx() -> Any:
    try:
        import networkx

        return networkx
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise MissingOSMDependency(
            "networkx is not installed; pip install 'networkx>=3.3'"
        ) from error


def _line_wkt(points: list[tuple[float, float]]) -> str | None:
    if len(points) < 2:
        return None
    body = ", ".join(f"{lon} {lat}" for lon, lat in points)
    return f"LINESTRING ({body})"


def edges_from_multigraph(
    graph: Any,
    *,
    relation: str = "street_segment",
    geometry_attribute: str = "geometry",
    evidence: list[str] | None = None,
) -> list[SpatialEdge]:
    """Convert a (Multi)(Di)Graph with ``x``/``y`` node attributes into typed edges.

    ``relation`` names the infrastructure relation explicitly, so a downstream reader can tell an OSM street
    segment from a corpus-attested relation before joining anything.
    """
    if not hasattr(graph, "edges"):  # pragma: no cover - defensive
        raise TypeError("not a networkx graph")
    directed = bool(graph.is_directed())
    if graph.is_multigraph():
        items = [(u, v, key, data) for u, v, key, data in graph.edges(keys=True, data=True)]
    else:
        items = [(u, v, 0, data) for u, v, data in graph.edges(data=True)]
    edges: list[SpatialEdge] = []
    for source, target, key, data in items:
        geometry = _geometry_for(graph, source, target, data, geometry_attribute)
        label = "->" if directed else "--"
        edges.append(
            SpatialEdge(
                edge_id=f"{source} {label} {target} [{key}]",
                source=str(source),
                target=str(target),
                relation=relation,
                directed=directed,
                geometry=geometry,
                evidence=list(evidence or []),
                notes=[
                    "infrastructure layer from a street network"
                    " (OSM topology is not the discursive-material assemblage graph)",
                ],
            )
        )
    return edges


def _geometry_for(
    graph: Any, source: Any, target: Any, data: dict[str, Any], attribute: str
) -> Geometry | None:
    shape = data.get(attribute)
    if shape is not None and hasattr(shape, "wkt"):
        return Geometry(wkt=str(shape.wkt), crs="EPSG:4326", geometry_type=str(shape.geom_type))
    if shape is not None and isinstance(shape, list) and len(shape) >= 2:
        # Some GraphML exports store the polyline as a coordinate list rather than a WKT string.
        wkt = _line_wkt([(float(lon), float(lat)) for lon, lat in shape])
        return Geometry(wkt=wkt, crs="EPSG:4326", geometry_type="LineString") if wkt else None
    source_node = graph.nodes[source]
    target_node = graph.nodes[target]
    try:
        wkt = _line_wkt(
            [
                (float(source_node["x"]), float(source_node["y"])),
                (float(target_node["x"]), float(target_node["y"])),
            ]
        )
    except (KeyError, TypeError):
        return None
    return Geometry(wkt=wkt, crs="EPSG:4326", geometry_type="LineString") if wkt else None


def load_graphml(path: str | Path | Any) -> Any:
    """Read an offline street graph. OSMnx is not required; a plain GraphML file is enough."""
    networkx = _networkx()
    return networkx.read_graphml(str(path))


__all__ = ["MissingOSMDependency", "edges_from_multigraph", "load_graphml"]
