"""The coordinate layer of a dashboard: it draws what is already authorised and computes nothing.

The component is deliberately dumb, and that is the contract. It receives a dataset and settings, and it never
geocodes, never calls a model and never reads the corpus — so a viewer opening a map cannot trigger a network
request to a gazetteer, and a strategy switched off cannot be quietly switched on by a page render. Two
settings stay independent: ``analysis_enabled`` may be false while ``map_visible`` is true, because a project
with authorised geodata must be able to show it without enabling an analysis.

What a map must not do is implied by what it shows. Undated events get their own layer instead of being placed
at an arbitrary date. A connection without a geometry is drawn dashed and labelled schematic, never as a route.
Features without coordinates are counted in a panel, so a sparse map reads as an incomplete corpus rather than
a quiet world. Restricted features are excluded from the public view and the exclusion is stated in the legend.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .models import SpatialDataset, SpatialFeature
from .settings import SpatialSettings

#: One colour per evidenced role, in a fixed order so two builds of the same data look the same.
ROLE_COLOURS: dict[str, str] = {
    "event_location": "#e4572e",
    "headquarters": "#17bebb",
    "publication_location": "#ffc914",
    "territory_discussed": "#76b041",
    "mention": "#8d99ae",
    "other": "#b8a1c9",
}


class MissingMapDependency(RuntimeError):
    """folium is not installed in this environment."""


_POINT = re.compile(r"^\s*POINT\s*(?:Z|M|ZM)?\s*\(\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)")


@dataclass
class MapView:
    """The rendered map (or none), the counts a reader needs, and the reasons for any omission."""

    map: Any | None
    counts: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def rendered(self) -> bool:
        return self.map is not None


def point_of(feature: SpatialFeature) -> tuple[float, float] | None:
    """(lat, lon) for a point feature, or none. Polygon and line features are not point markers."""
    if feature.geometry is None:
        return None
    match = _POINT.match(feature.geometry.wkt)
    if not match:
        return None
    lon, lat = float(match.group(1)), float(match.group(2))
    return (lat, lon)


def build_map(dataset: SpatialDataset, settings: SpatialSettings) -> MapView:
    """Build a Folium map of authorised, already-located features, events and schematic connections."""
    try:
        import folium
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise MissingMapDependency("folium is not installed; pip install -e '.[geo]'") from error

    counts = dict(dataset.missing_location_report())
    notes: list[str] = []

    if not settings.map_visible:
        return MapView(
            map=None, counts=counts, notes=["map_visible is false: no coordinate layer is rendered"]
        )

    features = dataset.mapped_features(include_restricted=settings.map.include_restricted)
    restricted_excluded = sum(
        1
        for feature in dataset.features
        if feature.is_located
        and feature.sensitivity == "restricted"
        and not settings.map.include_restricted
    )
    if restricted_excluded:
        notes.append(f"{restricted_excluded} restricted feature(s) are not shown in this view")

    points: dict[str, tuple[float, float]] = {}
    non_point: list[str] = []
    for feature in features:
        coordinate = point_of(feature)
        if coordinate is None:
            non_point.append(feature.feature_id)
            continue
        points[feature.feature_id] = coordinate
    if non_point:
        notes.append(
            f"{len(non_point)} non-point feature(s) are not drawn by the point layer: {non_point[:5]}"
        )

    limit = settings.map.max_features_without_tiles if not settings.map.tiles else None
    shown = features[:limit] if limit else features
    if limit and len(features) > limit:
        notes.append(
            f"point layer capped at {limit} features; raise map.max_features_without_tiles to show all"
        )

    centre = _centre(points.values())
    the_map = folium.Map(location=centre, zoom_start=5 if points else 2, tiles=settings.map.tiles)
    if settings.map.tiles is None:
        notes.append("no tile layer configured; the map draws no third-party basemap")

    if not points and not dataset.edges:
        the_map.get_root().html.add_child(
            folium.Element(
                '<div style="position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);'
                "font-family:sans-serif;background:#fff;padding:1rem 1.5rem;border:1px solid #ccc;"
                'z-index:9999">No located features: every location in this dataset is unresolved.</div>'
            )
        )
        return MapView(map=the_map, counts=counts, notes=notes)

    by_role: dict[str, list[SpatialFeature]] = {}
    for feature in shown:
        if feature.feature_id in points:
            by_role.setdefault(feature.role, []).append(feature)
    for role, group in sorted(by_role.items()):
        layer = folium.FeatureGroup(name=f"{role} ({len(group)})")
        colour = ROLE_COLOURS.get(role, ROLE_COLOURS["other"])
        for feature in group:
            lat, lon = points[feature.feature_id]
            folium.CircleMarker(
                location=(lat, lon),
                radius=6,
                color=colour,
                fill=True,
                fill_opacity=0.85,
                popup=folium.Popup(_popup_html(feature), max_width=360),
                tooltip=f"{feature.label} · {feature.role} · {feature.precision}",
            ).add_to(layer)
        layer.add_to(the_map)

    for layer in _event_layers(folium, dataset, points, settings):
        layer.add_to(the_map)

    edge_layer = folium.FeatureGroup(name=f"connections ({len(dataset.edges)})")
    drawn_edges = 0
    for edge in dataset.edges:
        if edge.sensitivity == "restricted" and not settings.map.include_restricted:
            continue
        geometry = _edge_coordinates(edge, points)
        if geometry is None:
            continue
        folium.PolyLine(
            locations=geometry,
            color="#555555",
            weight=1.5,
            opacity=0.8,
            dash_array="6,6" if edge.is_schematic else None,
            tooltip=f"{edge.relation} ({'schematic' if edge.is_schematic else 'with geometry'})",
            popup=folium.Popup(
                f"<b>{edge.relation}</b><br>{edge.source} → {edge.target}<br>"
                + (
                    "schematic connection: no physical route is asserted"
                    if edge.is_schematic
                    else "geometry supplied by the source layer"
                ),
                max_width=320,
            ),
        ).add_to(edge_layer)
        drawn_edges += 1
    if drawn_edges:
        edge_layer.add_to(the_map)

    the_map.get_root().html.add_child(folium.Element(_legend_html(by_role, counts, notes)))
    folium.LayerControl(collapsed=False).add_to(the_map)
    return MapView(map=the_map, counts=counts, notes=notes)


def _event_layers(
    folium: Any,
    dataset: SpatialDataset,
    points: dict[str, tuple[float, float]],
    settings: SpatialSettings,
) -> list[Any]:
    """One group per year, plus an explicit undated group; nothing is placed at an invented date."""
    grouped: dict[str, list[Any]] = {}
    for event in dataset.events:
        if event.sensitivity == "restricted" and not settings.map.include_restricted:
            continue
        coordinate = points.get(event.location_id or "")
        if coordinate is None:
            continue
        if (
            not settings.map.timeline_layers
            or event.temporal.kind == "unknown"
            or event.temporal.start is None
        ):
            key = "Undated events"
        else:
            key = str(event.temporal.start.year)
        grouped.setdefault(key, []).append(event)
    layers = []
    for key, events in sorted(grouped.items()):
        layer = folium.FeatureGroup(
            name=f"events {key} ({len(events)})"
            if key != "Undated events"
            else f"{key} ({len(events)})"
        )
        for event in events:
            coordinate = points.get(event.location_id or "")
            if coordinate is None:  # pragma: no cover - filtered above
                continue
            folium.Marker(
                location=coordinate,
                icon=folium.Icon(color="darkred", icon="info-sign"),
                popup=folium.Popup(_event_html(event), max_width=360),
                tooltip=f"{event.label} · {event.temporal.kind}",
            ).add_to(layer)
        layers.append(layer)
    return layers


def _edge_coordinates(
    edge: Any, points: dict[str, tuple[float, float]]
) -> list[tuple[float, float]] | None:
    if edge.geometry is not None:
        numbers = [
            float(value)
            for value in re.findall(r"-?\d+(?:\.\d+)?", edge.geometry.wkt.split("(", 1)[-1])
        ]
        if len(numbers) >= 4 and len(numbers) % 2 == 0:
            return [(numbers[index + 1], numbers[index]) for index in range(0, len(numbers), 2)]
        return None
    source = points.get(edge.source)
    target = points.get(edge.target)
    if source is None or target is None:
        return None
    return [source, target]


def _centre(points: Any) -> tuple[float, float]:
    values = list(points)
    if not values:
        return (0.0, 0.0)
    return (
        sum(lat for lat, _ in values) / len(values),
        sum(lon for _, lon in values) / len(values),
    )


def _popup_html(feature: SpatialFeature) -> str:
    evidence = ", ".join(feature.evidence[:4]) or "none recorded"
    source = (
        f'<br><a href="{feature.source_url}" target="_blank" rel="noopener">source</a>'
        if feature.source_url
        else ""
    )
    return (
        f"<b>{feature.label}</b><br>role: {feature.role}<br>precision: {feature.precision}"
        f"<br>review: {feature.review_status}<br>provider: {feature.provider or 'n/a'}"
        f"<br>evidence: {evidence}{source}"
    )


def _event_html(event: Any) -> str:
    temporal = event.temporal
    when = temporal.original_text or (
        temporal.start.isoformat() if temporal.start is not None else "unknown"
    )
    return (
        f"<b>{event.label}</b><br>time: {temporal.kind} ({when})"
        f"<br>precision: {temporal.precision}<br>review: {event.review_status}"
    )


def _legend_html(
    by_role: dict[str, list[SpatialFeature]], counts: dict[str, Any], notes: list[str]
) -> str:
    rows = "".join(
        f'<div><span style="display:inline-block;width:10px;height:10px;border-radius:50%;'
        f'background:{ROLE_COLOURS.get(role, ROLE_COLOURS["other"])};margin-right:6px"></span>'
        f"{role} ({len(group)})</div>"
        for role, group in sorted(by_role.items())
    )
    missing = (
        f'<div style="margin-top:6px;color:#444">without coordinates: '
        f"{counts.get('features_unlocated', 0)} feature(s), "
        f"{counts.get('nodes_unmapped', 0)} node(s), "
        f"{counts.get('events_without_location', 0)} event(s)</div>"
    )
    caveats = "".join(f'<div style="color:#666;font-size:11px">{note}</div>' for note in notes)
    return (
        '<div style="position:fixed;bottom:24px;left:24px;z-index:9999;background:rgba(255,255,255,.94);'
        'padding:10px 14px;border:1px solid #bbb;border-radius:4px;font-family:sans-serif;font-size:12px">'
        f"<b>Locations</b>{rows}{missing}{caveats}"
        '<div style="margin-top:6px;font-size:10px;color:#888">a map is a representation, not the assemblage</div>'
        "</div>"
    )


__all__ = ["ROLE_COLOURS", "MapView", "MissingMapDependency", "build_map", "point_of"]
