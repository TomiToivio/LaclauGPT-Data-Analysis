"""Spatial strategy (#843): the export surfaces, the street adapter, the GeoPackage view and the map.

Each test here answers one question that a picture cannot: did the round trip preserve the CRS and the WKT, did
the RDF keep the interval open-ended, did the map exclude restricted material, and did a page render call
anything. The libraries that are genuinely optional (GeoPandas, libpysal, Folium) are skipped with a reason when
absent rather than replaced by a mock that would prove nothing.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from laclaugpt_data_analysis.geo.models import (
    Geometry,
    SpatialDataset,
    SpatialEdge,
    SpatialEvent,
    SpatialFeature,
    SpatialNode,
    TemporalExtent,
)
from laclaugpt_data_analysis.geo.settings import MapSettings, SpatialSettings

POINT = Geometry(wkt="POINT (24.94 60.17)", crs="EPSG:4326", geometry_type="Point")


def dataset() -> SpatialDataset:
    line = Geometry(
        wkt="LINESTRING (24.9 60.1, 25.0 60.2)", crs="EPSG:4326", geometry_type="LineString"
    )
    return SpatialDataset(
        project_id="ai26",
        nodes=[
            SpatialNode(
                node_id="place:helsinki",
                kind="location",
                label="Helsinki",
                feature_id="place:helsinki",
            ),
            SpatialNode(node_id="place:unlocated", kind="location", label="Unknown site"),
            SpatialNode(node_id="actor:ministry", kind="institution", label="Ministry"),
        ],
        features=[
            SpatialFeature(
                feature_id="place:helsinki",
                label="Helsinki",
                role="headquarters",
                geometry=POINT,
                precision="locality",
                evidence=["ev-1"],
                source_url="https://example.invalid/doc/1",
            ),
            SpatialFeature(
                feature_id="place:restricted",
                label="Restricted Site",
                role="event_location",
                geometry=Geometry(wkt="POINT (25.0 60.2)", crs="EPSG:4326", geometry_type="Point"),
                precision="street",
                evidence=["ev-2"],
                sensitivity="restricted",
            ),
            SpatialFeature(
                feature_id="place:unlocated",
                label="Unknown site",
                role="mention",
                evidence=["ev-3"],
                notes=["no gazetteer match"],
            ),
        ],
        events=[
            SpatialEvent(
                event_id="event:summit",
                label="Summit",
                temporal=TemporalExtent(
                    kind="interval",
                    start=datetime(2019, 3, 1),
                    end=datetime(2019, 3, 3),
                    precision="day",
                    original_text="1–3 March 2019",
                ),
                location_id="place:helsinki",
                evidence=["ev-4"],
            ),
            SpatialEvent(
                event_id="event:ongoing",
                label="Ongoing dispute",
                temporal=TemporalExtent(
                    kind="ongoing", start=datetime(2024, 1, 1), precision="year"
                ),
                location_id="place:helsinki",
            ),
            SpatialEvent(
                event_id="event:undated",
                label="Undated meeting",
                temporal=TemporalExtent(kind="unknown"),
                location_id="place:helsinki",
            ),
        ],
        edges=[
            SpatialEdge(
                edge_id="edge:funds",
                source="actor:ministry",
                target="place:helsinki",
                relation="funds",
                evidence=["ev-5"],
            ),
            SpatialEdge(
                edge_id="edge:cable",
                source="place:helsinki",
                target="place:restricted",
                relation="cable",
                geometry=line,
            ),
        ],
    )


# --- GeoPandas round trip --------------------------------------------------------------------------


def test_geopackage_round_trip_preserves_crs_and_wkt(tmp_path) -> None:
    pytest.importorskip("geopandas")
    from laclaugpt_data_analysis.geo.frames import (
        feature_records,
        require_projected,
        round_trip,
        suggest_metric_crs,
        to_geodataframe,
    )

    frame = to_geodataframe(feature_records(dataset()), crs="EPSG:4326")
    assert len(frame) == 3, "all features are exported, including the unlocated one"
    assert str(frame.crs).upper() == "EPSG:4326"

    back, report = round_trip(frame, tmp_path / "features.gpkg", layer="features")
    assert report == {"crs_preserved": True, "wkt_preserved": True}
    assert len(back) == 3

    with pytest.raises(ValueError, match="geographic"):
        require_projected(frame)
    assert suggest_metric_crs(24.94, 60.17) == "EPSG:32635"


def test_metric_projection_makes_distance_measurable() -> None:
    geopandas = pytest.importorskip("geopandas")
    from laclaugpt_data_analysis.geo.frames import project, require_projected

    frame = geopandas.GeoDataFrame(
        {"feature_id": ["a"]},
        geometry=geopandas.points_from_xy([24.94], [60.17]),
        crs="EPSG:4326",
    )
    metric = require_projected(project(frame, "EPSG:3067"))
    assert metric.crs.is_projected
    assert metric.geometry.iloc[0].x > 1e5


# --- GeoSPARQL and OWL-Time -----------------------------------------------------------------------


def test_rdf_round_trip_keeps_geometry_time_and_schematic_edges() -> None:
    pytest.importorskip("rdflib")
    from laclaugpt_data_analysis.geo.rdf import dataset_from_graph, dataset_to_graph

    source = dataset()
    graph = dataset_to_graph(source, base_uri="https://example.invalid/ai26/")
    assert len(graph) > 20, "an empty graph would make the comparison meaningless"
    turtle = graph.serialize(format="turtle")
    assert "wktLiteral" in turtle
    from rdflib import URIRef
    from rdflib.namespace import RDF as RDFNS

    interval_type = URIRef("http://www.w3.org/2006/time#Interval")
    assert (None, RDFNS.type, interval_type) in graph, (
        "the bounded event must be an OWL-Time interval"
    )
    assert "time" in turtle

    back = dataset_from_graph(graph, base_uri="https://example.invalid/ai26/")
    assert back.project_id == "ai26", "the export must say which project it belongs to"
    assert len(back.features) == len(source.features) == 3
    located = next(item for item in back.features if item.feature_id == "place:helsinki")
    assert located.geometry is not None
    assert located.geometry.wkt == POINT.wkt
    assert located.geometry.crs == "EPSG:4326"
    assert located.role == "headquarters"

    ongoing = next(item for item in back.events if item.event_id == "event:ongoing")
    assert ongoing.temporal.kind == "ongoing"
    assert ongoing.temporal.end is None, "an open-ended process must come back open-ended"
    interval = next(item for item in back.events if item.event_id == "event:summit")
    assert interval.temporal.start.year == 2019 and interval.temporal.end is not None
    undated = next(item for item in back.events if item.event_id == "event:undated")
    assert undated.temporal.kind == "unknown" and undated.temporal.start is None

    edges = {item.edge_id: item for item in back.edges}
    assert edges["edge:funds"].is_schematic is True
    assert edges["edge:cable"].is_schematic is False
    assert edges["edge:funds"].directed is True


# --- PySAL smoke test -----------------------------------------------------------------------------


def test_spatial_weights_and_morans_i_are_a_smoke_test_not_a_finding() -> None:
    geopandas = pytest.importorskip("geopandas")
    pytest.importorskip("libpysal")
    pytest.importorskip("esda")
    from shapely.geometry import box

    from laclaugpt_data_analysis.geo.weights import describe, morans_i, queen_contiguity

    cells = [
        {"feature_id": f"cell-{row}-{column}", "geometry": box(column, row, column + 1, row + 1)}
        for row in range(3)
        for column in range(3)
    ]
    frame = geopandas.GeoDataFrame(cells, crs="EPSG:3067")
    weights = queen_contiguity(frame)
    report = describe(weights)
    assert report["n"] == 9
    assert report["n_islands"] == 0, (
        "a full 3x3 grid has no islands; losing one would hide a defect"
    )

    result = morans_i(frame, list(range(9)), weights=weights, permutations=99)
    assert result["measure"] == "morans_i"
    assert result["n"] == 9
    assert 0.0 <= result["p_sim"] <= 1.0
    assert result["interpretation"].startswith("exploratory")


def test_queen_contiguity_refuses_points() -> None:
    geopandas = pytest.importorskip("geopandas")
    pytest.importorskip("libpysal")
    from laclaugpt_data_analysis.geo.weights import queen_contiguity

    points = geopandas.GeoDataFrame(
        {"feature_id": ["a", "b"]},
        geometry=geopandas.points_from_xy([0, 1], [0, 1]),
        crs="EPSG:3067",
    )
    with pytest.raises(ValueError, match="polygons"):
        queen_contiguity(points)


# --- OSM adapter ----------------------------------------------------------------------------------


def test_multigraph_keeps_parallel_edges_and_direction() -> None:
    networkx = pytest.importorskip("networkx")
    from laclaugpt_data_analysis.geo.osm import edges_from_multigraph

    graph = networkx.MultiDiGraph()
    graph.add_node("n1", x=24.9, y=60.1)
    graph.add_node("n2", x=25.0, y=60.2)
    graph.add_edge("n1", "n2", key=0)
    graph.add_edge("n1", "n2", key=1)
    graph.add_edge("n2", "n1", key=0)

    edges = edges_from_multigraph(graph)
    assert len(edges) == 3, "two carriageways and one return direction are three edges"
    assert {edge.directed for edge in edges} == {True}
    assert all(edge.relation == "street_segment" for edge in edges)
    assert all(edge.geometry is not None for edge in edges)
    assert any(
        "not the discursive-material assemblage graph" in note
        for edge in edges
        for note in edge.notes
    )


# --- GeoPackage read-only interface ----------------------------------------------------------------


def test_geopackage_catalogue_is_read_only(tmp_path) -> None:
    pytest.importorskip("geopandas")
    from laclaugpt_data_analysis.geo.frames import (
        feature_records,
        to_geodataframe,
        write_geopackage,
    )
    from laclaugpt_data_analysis.geo.qgis import (
        GeoPackageError,
        GeoPackageReader,
        describe_geopackage,
    )

    frame = to_geodataframe(feature_records(dataset()), crs="EPSG:4326")
    path = write_geopackage(frame, tmp_path / "features.gpkg", layer="features")

    with GeoPackageReader(path) as reader:
        assert reader.layers() == ["features"]
        info = reader.describe("features")
        assert info.crs == "EPSG:4326"
        assert info.feature_count == 3
        assert info.geometry_type.upper() == "POINT"
        rows = reader.sample("features", limit=2)
        assert len(rows) == 2 and "label" in rows[0]
        with pytest.raises(Exception):  # noqa: B017 - sqlite3 refuses a write on a read-only handle
            reader._connection.execute('DELETE FROM "features"')

    catalogue = describe_geopackage(path)
    assert catalogue["layers"][0]["layer"] == "features"

    with pytest.raises(GeoPackageError, match="no GeoPackage"):
        GeoPackageReader(tmp_path / "missing.gpkg")


# --- Folium coordinate layer -----------------------------------------------------------------------


def _settings(**map_overrides) -> SpatialSettings:
    return SpatialSettings(
        project_id="ai26",
        analysis_enabled=False,
        map_visible=True,
        map=MapSettings(**map_overrides),
    )


def test_map_excludes_restricted_material_and_counts_what_is_missing(tmp_path) -> None:
    pytest.importorskip("folium")
    from laclaugpt_data_analysis.geo.folium_map import build_map

    view = build_map(dataset(), _settings())
    assert view.rendered is True
    html = view.map.get_root().render()
    assert "Helsinki" in html
    assert "Restricted Site" not in html, "a restricted feature must not appear in a public view"
    assert any("restricted" in note for note in view.notes)
    assert view.counts["features_unlocated"] == 1
    assert view.counts["nodes_unmapped"] == 2
    assert view.counts["unmapped_node_ids"] == ["actor:ministry", "place:unlocated"]
    assert view.counts["events_without_location"] == 0
    # The undated event has its own layer instead of an invented year.
    assert "Undated events" in html

    view_all = build_map(dataset(), _settings(include_restricted=True))
    assert "Restricted Site" in view_all.map.get_root().render()


def test_map_visibility_and_analysis_are_independent() -> None:
    pytest.importorskip("folium")
    from laclaugpt_data_analysis.geo.folium_map import build_map

    hidden = build_map(dataset(), SpatialSettings(project_id="ai26", map_visible=False))
    assert hidden.map is None
    assert any("map_visible" in note for note in hidden.notes)

    # analysis_enabled false, map_visible true: the map still draws.
    view = build_map(
        dataset(), SpatialSettings(project_id="ai26", analysis_enabled=False, map_visible=True)
    )
    assert view.rendered is True


def test_empty_dataset_renders_an_explicit_empty_state() -> None:
    pytest.importorskip("folium")
    from laclaugpt_data_analysis.geo.folium_map import build_map

    empty = SpatialDataset(
        project_id="ai26",
        features=[
            SpatialFeature(feature_id="place:x", label="X", role="mention", evidence=["ev-1"])
        ],
    )
    view = build_map(empty, _settings())
    assert view.rendered is True
    assert "No located features" in view.map.get_root().render()


def test_map_never_calls_a_geocoder(tmp_path, monkeypatch) -> None:
    """The component takes no geocoder and imports no geocoding module: a render cannot trigger a lookup."""
    pytest.importorskip("folium")
    from laclaugpt_data_analysis.geo import folium_map

    assert "geocoding" not in folium_map.__dict__
    source = Path(folium_map.__file__).read_text(encoding="utf-8")
    assert "GeocodingService" not in source
    assert "geopy" not in source


# --- entry point ----------------------------------------------------------------------------------


def test_check_and_dry_run_write_nothing(tmp_path, capsys) -> None:
    pytest.importorskip("geopandas")
    from analytical_strategies.spatial_discursive_material_analysis import (
        spatial_discursive_material_analysis as strategy,
    )

    root = Path(__file__).resolve().parents[1]
    example = (
        root
        / "analytical_strategies"
        / "spatial_discursive_material_analysis"
        / "settings.example.json"
    )
    assert strategy.main(["--settings", str(example), "--check"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["analysis_enabled"] is False
    assert "geopandas" in report["dependencies"]

    references = tmp_path / "places.jsonl"
    references.write_text(
        json.dumps(
            {
                "feature_id": "place:testville",
                "label": "Testville",
                "role": "event_location",
                "evidence": ["ev-1"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        json.dumps(
            {
                "project_id": "ai26",
                "analysis_enabled": False,
                "map_visible": True,
                "geocoding": {"cache_path": str(tmp_path / "cache.sqlite3")},
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "run"
    assert (
        strategy.main(
            ["--settings", str(settings_file), "--dry-run", "--references-jsonl", str(references)]
        )
        == 0
    )
    dry = json.loads(capsys.readouterr().out)
    assert dry["statuses"] == {"abstained": 1}
    assert dry["written"] == []
    assert not out.exists()

    assert (
        strategy.main(
            [
                "--settings",
                str(settings_file),
                "--references-jsonl",
                str(references),
                "--out",
                str(out),
            ]
        )
        == 2
    ), "a real run refuses to compute while analysis_enabled is false"
    assert not out.exists()


def test_real_run_produces_a_manifest_and_a_geopackage(tmp_path) -> None:
    pytest.importorskip("geopandas")
    from analytical_strategies.spatial_discursive_material_analysis import (
        spatial_discursive_material_analysis as strategy,
    )

    gazetteer = tmp_path / "gazetteer.json"
    gazetteer.write_text(
        json.dumps(
            {"places": [{"label": "Testville", "lon": 10.5, "lat": 60.1, "precision": "locality"}]}
        ),
        encoding="utf-8",
    )
    references = tmp_path / "places.jsonl"
    references.write_text(
        json.dumps(
            {
                "feature_id": "place:testville",
                "label": "Testville",
                "role": "headquarters",
                "evidence": ["ev-1"],
                "source_url": "https://example.invalid/doc",
            }
        )
        + "\n"
        + json.dumps({"feature_id": "place:nowhere", "label": "Nowhere", "evidence": ["ev-2"]})
        + "\n",
        encoding="utf-8",
    )
    settings_file = tmp_path / "settings.json"
    settings_file.write_text(
        json.dumps(
            {
                "project_id": "ai26",
                "analysis_enabled": True,
                "map_visible": True,
                "geocoding": {
                    "gazetteer_path": str(gazetteer),
                    "cache_path": str(tmp_path / "cache.sqlite3"),
                },
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "run"
    assert (
        strategy.main(
            [
                "--settings",
                str(settings_file),
                "--references-jsonl",
                str(references),
                "--out",
                str(out),
                "--export",
                "geopackage",
                "--export",
                "rdf",
            ]
        )
        == 0
    )
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["statuses"] == {"abstained": 1, "resolved": 1}
    assert manifest["counts"]["features_located"] == 1
    assert manifest["counts"]["nodes_unmapped"] == 1, (
        "the resolved node must not be reported as unmapped"
    )
    assert manifest["counts"]["unmapped_node_ids"] == ["place:nowhere"]
    assert any(path.endswith("features.gpkg") for path in manifest["outputs"])
    assert (out / "dataset.ttl").is_file()
