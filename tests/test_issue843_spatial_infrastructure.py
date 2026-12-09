"""Issue #843 — Spatial Discursive-Material Analysis: contract, temporal semantics, geocoding.

Synthetic fixtures only. The acceptance clauses tested here are the ones that can be proven without a
GIS installation and without any empirical layer: unmapped nodes, ambiguous mentions, interval and
ongoing events, multiple location roles per entity, directed and schematic edges, geocoding
caching/abstention/privacy/provider failure, and GeoJSON round-trip identity.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from analytical_strategies.spatial_discursive_material_analysis import (
    EdgeKind,
    Event,
    Geocoder,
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

TZ = timezone.utc
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=TZ)


def _point(lon: float = 24.9384, lat: float = 60.1699) -> Geometry:
    return Geometry(f"POINT ({lon} {lat})")


class GeometryTests(unittest.TestCase):
    def test_point_converts_to_geojson(self) -> None:
        geometry = _point().as_geojson_geometry()
        self.assertEqual(geometry["type"], "Point")
        self.assertAlmostEqual(geometry["coordinates"][0], 24.9384)

    def test_linestring_keeps_all_vertices(self) -> None:
        line = Geometry("LINESTRING (24.9 60.1, 25.0 60.2, 25.1 60.3)")
        coordinates = line.as_geojson_geometry()["coordinates"]
        self.assertEqual(len(coordinates), 3)

    def test_unknown_shape_is_refused_rather_than_approximated(self) -> None:
        with self.assertRaises(ValueError):
            Geometry("CIRCLE (24.9 60.1, 1)")

    def test_polygon_without_gis_is_refused_with_an_actionable_error(self) -> None:
        with self.assertRaises(NotImplementedError):
            Geometry("POLYGON ((0 0, 1 0, 1 1, 0 0))").as_geojson_geometry()

    def test_crs_is_required(self) -> None:
        with self.assertRaises(ValueError):
            Geometry("POINT (0 0)", crs="")

    def test_haversine_smoke_test(self) -> None:
        # Helsinki–Tampere is about 160 km.
        distance = haversine_km(24.9384, 60.1699, 23.7610, 61.4978)
        self.assertTrue(150 < distance < 170, msg=str(distance))


class TemporalTests(unittest.TestCase):
    def test_interval_overlap_not_start_date(self) -> None:
        event = Event(
            "ev:1", "Summit", start=NOW - timedelta(days=10), end=NOW + timedelta(days=10)
        )
        self.assertTrue(event.overlap(NOW - timedelta(days=1), NOW))

    def test_event_entirely_before_the_window_does_not_overlap(self) -> None:
        event = Event("ev:2", "Past", start=NOW - timedelta(days=9), end=NOW - timedelta(days=8))
        self.assertFalse(event.overlap(NOW - timedelta(days=5), NOW))

    def test_ongoing_event_overlaps_a_later_window(self) -> None:
        event = Event(
            "ev:3", "Ongoing", start=NOW - timedelta(days=30), precision=TemporalPrecision.ONGOING
        )
        self.assertTrue(event.ongoing)
        self.assertTrue(event.overlap(NOW, NOW + timedelta(days=1)))

    def test_undated_event_is_separate_and_overlaps_nothing(self) -> None:
        event = Event("ev:4", "Undated")
        self.assertTrue(event.undated)
        self.assertFalse(event.overlap(NOW, NOW + timedelta(days=1)))

    def test_end_before_start_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            Event("ev:5", "Broken", start=NOW, end=NOW - timedelta(days=1))

    def test_naive_dates_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            Event("ev:6", "Naive", start=datetime(2026, 12, 9, 12, 0))


class GeocodingTests(unittest.TestCase):
    def test_offline_gazetteer_resolves_without_network(self) -> None:
        geocoder = Geocoder(
            gazetteer={"helsinki": (24.9384, 60.1699, Precision.CITY)},
        )
        result = geocoder.resolve("Helsinki", canonical_id="loc:helsinki")
        self.assertIs(result.status, GeocodeStatus.RESOLVED)
        self.assertEqual(result.provider, "offline_gazetteer")

    def test_second_lookup_is_a_cache_hit_and_does_not_call_the_provider(self) -> None:
        calls: list[str] = []

        def provider(query: str):
            calls.append(query)
            return 24.9384, 60.1699, Precision.CITY, 0.9

        geocoder = Geocoder(policy=GeocodingPolicy(allow_remote=True), provider=provider)
        first = geocoder.resolve("Helsinki")
        second = geocoder.resolve("helsinki")
        self.assertIs(first.status, GeocodeStatus.RESOLVED)
        self.assertIs(second.status, GeocodeStatus.CACHED)
        self.assertEqual(len(calls), 1)

    def test_remote_is_disabled_by_default_and_abstains(self) -> None:
        result = Geocoder(provider=lambda q: (0.0, 0.0, Precision.CITY, 0.99)).resolve("Tampere")
        self.assertIs(result.status, GeocodeStatus.ABSTAINED)
        self.assertEqual(result.reason, "remote_disabled")

    def test_restricted_record_is_refused_locally(self) -> None:
        called: list[str] = []
        geocoder = Geocoder(
            policy=GeocodingPolicy(allow_remote=True),
            provider=lambda q: (called.append(q), (0.0, 0.0, Precision.CITY, 1.0))[1],
        )
        result = geocoder.resolve("Helsinki", restricted=True)
        self.assertIs(result.status, GeocodeStatus.REFUSED)
        self.assertEqual(called, [])

    def test_private_address_is_refused(self) -> None:
        result = Geocoder(
            policy=GeocodingPolicy(allow_remote=True),
            provider=lambda q: (0.0, 0.0, Precision.CITY, 1.0),
        ).resolve("Mannerheimintie 1", context="kotiosoite")
        self.assertIs(result.status, GeocodeStatus.REFUSED)
        self.assertEqual(result.reason, "private_address")

    def test_low_confidence_abstains(self) -> None:
        geocoder = Geocoder(
            policy=GeocodingPolicy(allow_remote=True, min_confidence=0.8),
            provider=lambda q: (24.9, 60.1, Precision.CITY, 0.4),
        )
        result = geocoder.resolve("Somewhere")
        self.assertIs(result.status, GeocodeStatus.ABSTAINED)
        self.assertIn("below_min_confidence", result.reason)

    def test_provider_error_is_reported_not_raised(self) -> None:
        def provider(query: str):
            raise TimeoutError("slow provider")

        result = Geocoder(policy=GeocodingPolicy(allow_remote=True), provider=provider).resolve(
            "Turku"
        )
        self.assertIs(result.status, GeocodeStatus.PROVIDER_ERROR)
        self.assertIn("TimeoutError", result.reason)

    def test_rate_limit_stops_before_the_provider(self) -> None:
        geocoder = Geocoder(
            policy=GeocodingPolicy(allow_remote=True, max_requests_per_run=1),
            provider=lambda q: (24.9, 60.1, Precision.CITY, 0.95),
        )
        geocoder.resolve("Oulu")
        second = geocoder.resolve("Rovaniemi")
        self.assertIs(second.status, GeocodeStatus.ABSTAINED)
        self.assertEqual(second.reason, "rate_limited")

    def test_empty_query_abstains(self) -> None:
        self.assertIs(Geocoder().resolve("   ").status, GeocodeStatus.ABSTAINED)


class RecordTests(unittest.TestCase):
    def _record(self) -> SpatialRecord:
        return SpatialRecord(
            source_id="https://example.org/a",
            features=(
                LocationFeature(
                    "loc:helsinki",
                    "Helsinki",
                    _point(),
                    LocationRole.EVENT_LOCATION,
                    Precision.CITY,
                    ReviewStatus.APPROVED,
                    ("quote-1",),
                ),
                LocationFeature(
                    "loc:unknown",
                    "Unclear place",
                    None,
                    LocationRole.MENTION,
                    Precision.UNKNOWN,
                    ReviewStatus.UNREVIEWED,
                    ("quote-2",),
                ),
            ),
            events=(
                Event(
                    "ev:1",
                    "Protest",
                    start=NOW,
                    end=NOW + timedelta(hours=2),
                    precision=TemporalPrecision.DAY,
                    evidence=("quote-1",),
                ),
            ),
            edges=(
                SpatialEdge(
                    "edge:1",
                    "loc:helsinki",
                    "loc:unknown",
                    "articulates",
                    kind=EdgeKind.SCHEMATIC,
                    evidence=("quote-2",),
                ),
            ),
        )

    def test_unmapped_feature_is_kept_and_flagged(self) -> None:
        record = self._record()
        self.assertEqual(
            [feature.canonical_id for feature in record.unmapped_features], ["loc:unknown"]
        )
        payload = record.to_geojson()
        unmapped = [
            item for item in payload["features"] if item["properties"].get("mapped") is False
        ]
        self.assertEqual(len(unmapped), 1)
        self.assertIsNone(unmapped[0]["geometry"])

    def test_edge_without_route_is_schematic_not_infrastructure(self) -> None:
        payload = self._record().to_geojson()
        edge = [item for item in payload["features"] if item["properties"].get("edge_id")][0]
        self.assertEqual(edge["properties"]["kind"], "schematic")
        self.assertIsNone(edge["geometry"])

    def test_geojson_round_trip_keeps_identity_and_geometry(self) -> None:
        record = self._record()
        with tempfile.TemporaryDirectory() as tmp:
            path = dump_geojson(record, str(Path(tmp) / "out.geojson"))
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertEqual(payload["type"], "FeatureCollection")
        ids = [item["properties"].get("canonical_id") for item in payload["features"]]
        self.assertIn("loc:helsinki", ids)
        point = [
            item
            for item in payload["features"]
            if item["properties"].get("canonical_id") == "loc:helsinki"
        ][0]
        self.assertEqual(point["geometry"]["type"], "Point")

    def test_multiple_roles_for_one_place_are_preserved(self) -> None:
        record = SpatialRecord(
            source_id="s",
            features=(
                LocationFeature("loc:helsinki", "Helsinki", _point(), LocationRole.HEADQUARTERS),
                LocationFeature(
                    "loc:helsinki", "Helsinki", _point(), LocationRole.PUBLICATION_LOCATION
                ),
            ),
        )
        payload = record.to_geojson()
        roles = {item["properties"]["role"] for item in payload["features"]}
        self.assertEqual(roles, {"headquarters", "publication_location"})

    def test_geodataframe_requires_the_optional_extra(self) -> None:
        """Simulate the absent dependency instead of relying on it being absent.

        The venv had no geopandas when this test was written; an hour later the extra was installed and
        the test began failing for the wrong reason. Making the import fail on purpose tests the code
        path in either world.
        """
        import sys

        saved = {name: sys.modules.get(name) for name in ("geopandas", "shapely")}
        for name in saved:
            sys.modules[name] = None  # importing these now raises ImportError
        try:
            with self.assertRaises(RuntimeError) as context:
                to_geodataframe(self._record())
            self.assertIn("spatial", str(context.exception))
        finally:
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module


if __name__ == "__main__":
    unittest.main()
