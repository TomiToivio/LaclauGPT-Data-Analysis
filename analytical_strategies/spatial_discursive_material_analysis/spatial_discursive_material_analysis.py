"""Spatial Discursive-Material Analysis: reusable geographic infrastructure (issue #843).

This module is the *infrastructure* half of the strategy, not its empirical content. It provides the
contract, the temporal semantics and the geocoding discipline that a spatial analysis of a
discursive-material knot needs — and nothing that decides what to analyse.

Three rules are structural:

* **A map is a projection, not the ontology.** Coordinates are a representation of one layer of an
  assemblage; a point on a map does not assert an articulation, a cause or a relation. Every feature
  therefore carries its evidence and its review status, and edges without a known physical route are
  marked ``schematic`` instead of being drawn as infrastructure.
* **No guessed coordinates.** Geocoding is opt-in, provider-attributed, cached, and abstains rather
  than guessing. Restricted text and private addresses are refused locally, before any request.
* **Event time is not publication time.** Intervals are compared by overlap, ongoing events are not
  closed by their start date, and undated events are kept in a separate, explicitly undated cohort.

Nothing here runs by default: the strategy is disabled unless a study configures it.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Callable, Mapping

WGS84 = "EPSG:4326"
#: Metres per degree at the equator; only used for the documented haversine smoke test.
_EARTH_RADIUS_M = 6_371_008.8


class LocationRole(StrEnum):
    """What a place *is* in the record — never inferred from proximity."""

    MENTION = "mention"
    EVENT_LOCATION = "event_location"
    HEADQUARTERS = "headquarters"
    PUBLICATION_LOCATION = "publication_location"
    TERRITORY_DISCUSSED = "territory_discussed"
    OTHER = "other"


class Precision(StrEnum):
    EXACT = "exact"
    CITY = "city"
    REGION = "region"
    COUNTRY = "country"
    UNKNOWN = "unknown"


class ReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    APPROVED = "approved"
    REJECTED = "rejected"


class TemporalPrecision(StrEnum):
    INSTANT = "instant"
    DAY = "day"
    RANGE = "range"
    ONGOING = "ongoing"
    UNKNOWN = "unknown"


class EdgeKind(StrEnum):
    EVIDENCED_ROUTE = "evidenced_route"
    SCHEMATIC = "schematic"


@dataclass(frozen=True)
class Geometry:
    """WKT geometry with an explicit CRS. Stored as text so no GIS dependency is required to hold it."""

    wkt: str
    crs: str = WGS84

    def __post_init__(self) -> None:
        shape = self.wkt.strip().split("(", 1)[0].strip().upper()
        allowed = {
            "POINT",
            "LINESTRING",
            "POLYGON",
            "MULTIPOINT",
            "MULTILINESTRING",
            "MULTIPOLYGON",
        }
        if shape not in allowed:
            raise ValueError(f"unsupported WKT geometry type: {shape!r}")
        if not self.crs:
            raise ValueError("a geometry needs an explicit CRS")

    def as_geojson_geometry(
        self,
        *,
        to_wgs84: Callable[[float, float], tuple[float, float]] | None = None,
        source_crs: str | None = None,
    ) -> dict[str, Any]:
        """GeoJSON geometry for points and lines without any GIS library.

        Anything with an interior (polygons and their multi-forms) is refused here rather than
        simplified: a silently re-projected polygon is worse than an honest refusal.
        """
        kind, _, rest = self.wkt.strip().partition("(")
        kind = kind.strip().upper()
        inner = rest.rstrip(")")
        if kind == "POINT":
            lon, lat = (float(part) for part in inner.split())
            if to_wgs84 is not None and source_crs and source_crs != WGS84:
                lon, lat = to_wgs84(lon, lat)
            return {"type": "Point", "coordinates": [lon, lat]}
        if kind in ("LINESTRING", "MULTILINESTRING"):
            coordinates = [
                [float(value) for value in pair.split()[:2]]
                for pair in re.findall(r"[-+]?\d+(?:\.\d+)?\s+[-+]?\d+(?:\.\d+)?", inner)
            ]
            return {"type": "LineString", "coordinates": coordinates}
        raise NotImplementedError(
            f"{kind} needs a real GIS library (geopandas/shapely); this module refuses to "
            "approximate it"
        )


@dataclass(frozen=True)
class LocationFeature:
    canonical_id: str
    label: str
    geometry: Geometry | None
    role: LocationRole = LocationRole.MENTION
    precision: Precision = Precision.UNKNOWN
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    evidence: tuple[str, ...] = ()
    provider: str = ""
    confidence: float | None = None
    alternatives: tuple[str, ...] = ()

    @property
    def mapped(self) -> bool:
        return self.geometry is not None


@dataclass(frozen=True)
class Event:
    """A date range that refuses to invent the dates it does not have."""

    canonical_id: str
    label: str
    start: datetime | None = None
    end: datetime | None = None
    precision: TemporalPrecision = TemporalPrecision.UNKNOWN
    timezone_name: str = ""
    evidence: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value in (self.start, self.end):
            if value is not None and value.tzinfo is None:
                raise ValueError("event dates must carry a timezone")
        if self.start and self.end and self.end < self.start:
            raise ValueError("event end precedes its start")

    @property
    def ongoing(self) -> bool:
        return self.precision is TemporalPrecision.ONGOING or (
            self.start is not None and self.end is None
        )

    @property
    def undated(self) -> bool:
        return self.start is None and self.end is None

    def overlap(self, window_start: datetime, window_end: datetime) -> bool:
        """Interval overlap, not a start-date comparison.

        An ongoing event overlaps every window that begins after it started; an undated event never
        overlaps anything, because "we do not know" is not "it happened".
        """
        if self.undated:
            return False
        start = self.start or window_start
        end = self.end if self.end is not None else window_end
        return start <= window_end and end >= window_start


@dataclass(frozen=True)
class SpatialEdge:
    edge_id: str
    source: str
    target: str
    relation: str
    directed: bool = True
    kind: EdgeKind = EdgeKind.SCHEMATIC
    evidence: tuple[str, ...] = ()
    geometry: Geometry | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None


@dataclass(frozen=True)
class SpatialRecord:
    """One analysed record's spatial projection: features, events and edges, plus what is missing."""

    source_id: str
    project_id: str = "ai26"
    features: tuple[LocationFeature, ...] = ()
    events: tuple[Event, ...] = ()
    edges: tuple[SpatialEdge, ...] = ()
    contract_version: str = "spatial-v1"

    @property
    def unmapped_features(self) -> tuple[LocationFeature, ...]:
        return tuple(feature for feature in self.features if not feature.mapped)

    def to_geojson(self) -> dict[str, Any]:
        """A FeatureCollection that keeps unmapped features as non-geometric, explicitly flagged rows."""
        features: list[dict[str, Any]] = []
        for feature in self.features:
            properties = {
                "canonical_id": feature.canonical_id,
                "label": feature.label,
                "role": feature.role.value,
                "precision": feature.precision.value,
                "review_status": feature.review_status.value,
                "evidence": list(feature.evidence),
                "provider": feature.provider,
                "confidence": feature.confidence,
                "mapped": feature.mapped,
            }
            if feature.mapped and feature.geometry is not None:
                geometry = feature.geometry.as_geojson_geometry(source_crs=feature.geometry.crs)
            else:
                # A GeoJSON feature with null geometry is the honest representation of "not located".
                geometry = None
            features.append({"type": "Feature", "geometry": geometry, "properties": properties})
        for edge in self.edges:
            features.append(
                {
                    "type": "Feature",
                    "geometry": (
                        edge.geometry.as_geojson_geometry(source_crs=edge.geometry.crs)
                        if edge.geometry is not None
                        else None
                    ),
                    "properties": {
                        "edge_id": edge.edge_id,
                        "source": edge.source,
                        "target": edge.target,
                        "relation": edge.relation,
                        "directed": edge.directed,
                        "kind": edge.kind.value,
                        "evidence": list(edge.evidence),
                    },
                }
            )
        return {"type": "FeatureCollection", "features": features}


# --------------------------------------------------------------------------------------------
# Geocoding: opt-in, cached, attributed, and allowed to abstain
# --------------------------------------------------------------------------------------------


class GeocodeStatus(StrEnum):
    RESOLVED = "resolved"
    CACHED = "cached"
    ABSTAINED = "abstained"
    REFUSED = "refused"
    PROVIDER_ERROR = "provider_error"


@dataclass(frozen=True)
class GeocodeResult:
    status: GeocodeStatus
    canonical_id: str = ""
    lon: float | None = None
    lat: float | None = None
    precision: Precision = Precision.UNKNOWN
    provider: str = ""
    confidence: float | None = None
    reason: str = ""


#: Words that indicate a private residence rather than a public place.
_PRIVATE_MARKERS = (
    "kotiosoite",
    "kotikatu",
    "home address",
    "private address",
    "asunto",
    "henkilökohtainen",
)


@dataclass
class GeocodingPolicy:
    """What may leave the machine, and under what conditions."""

    allow_remote: bool = False
    max_requests_per_run: int = 50
    min_confidence: float = 0.6
    restricted_markers: tuple[str, ...] = ("restricted", "confidential", "sensitive", "private")


@dataclass
class Geocoder:
    """A geocoding adapter that caches, attributes and abstains.

    ``provider`` is any callable ``(query) -> (lon, lat, precision, confidence)`` or raises. With
    ``allow_remote=False`` the remote callable is never invoked; only the offline gazetteer answers.
    """

    policy: GeocodingPolicy = field(default_factory=GeocodingPolicy)
    gazetteer: Mapping[str, tuple[float, float, Precision]] = field(default_factory=dict)
    provider: Callable[[str], tuple[float, float, Precision, float]] | None = None
    _cache: dict[str, GeocodeResult] = field(default_factory=dict)
    _calls: int = 0

    def resolve(
        self,
        query: str,
        *,
        canonical_id: str = "",
        restricted: bool = False,
        context: str = "",
    ) -> GeocodeResult:
        text = (query or "").strip()
        if not text:
            return GeocodeResult(GeocodeStatus.ABSTAINED, canonical_id, reason="empty_query")

        key = text.casefold()
        cached = self._cache.get(key)
        if cached is not None:
            return GeocodeResult(
                GeocodeStatus.CACHED,
                canonical_id or cached.canonical_id,
                cached.lon,
                cached.lat,
                cached.precision,
                cached.provider,
                cached.confidence,
                "cache_hit",
            )

        if restricted:
            return GeocodeResult(GeocodeStatus.REFUSED, canonical_id, reason="restricted_record")
        haystack = f"{text} {context}".casefold()
        if any(marker in haystack for marker in self.policy.restricted_markers):
            return GeocodeResult(GeocodeStatus.REFUSED, canonical_id, reason="restricted_marker")
        if any(marker in haystack for marker in _PRIVATE_MARKERS):
            return GeocodeResult(GeocodeStatus.REFUSED, canonical_id, reason="private_address")

        local = self.gazetteer.get(key)
        if local is not None:
            lon, lat, precision = local
            result = GeocodeResult(
                GeocodeStatus.RESOLVED,
                canonical_id,
                lon,
                lat,
                precision,
                "offline_gazetteer",
                1.0,
                "gazetteer",
            )
            self._cache[key] = result
            return result

        if not self.policy.allow_remote or self.provider is None:
            return GeocodeResult(GeocodeStatus.ABSTAINED, canonical_id, reason="remote_disabled")
        if self._calls >= self.policy.max_requests_per_run:
            return GeocodeResult(GeocodeStatus.ABSTAINED, canonical_id, reason="rate_limited")

        self._calls += 1
        try:
            lon, lat, precision, confidence = self.provider(text)
        except Exception as exc:  # noqa: BLE001 - a provider failure is a finding, not a crash
            # The exception CLASS is part of the finding: "timeout" and "unauthorised" need different
            # remedies, and a bare message string loses that distinction.
            return GeocodeResult(
                GeocodeStatus.PROVIDER_ERROR,
                canonical_id,
                reason=f"provider_error:{type(exc).__name__}:{exc}",
            )

        if confidence < self.policy.min_confidence:
            return GeocodeResult(
                GeocodeStatus.ABSTAINED, canonical_id, reason=f"below_min_confidence:{confidence}"
            )
        result = GeocodeResult(
            GeocodeStatus.RESOLVED,
            canonical_id,
            lon,
            lat,
            precision,
            self._provider_name(),
            confidence,
            "provider",
        )
        self._cache[key] = result
        return result

    def _provider_name(self) -> str:
        return getattr(self.provider, "__name__", "remote_provider")


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance — the smoke test for coordinate handling, not an analysis metric."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_M * math.asin(math.sqrt(a)) / 1000.0


def to_geodataframe(record: SpatialRecord) -> Any:
    """Build a GeoDataFrame — only when geopandas is installed, and never silently.

    The rest of this module works without any GIS dependency; this is the one function that needs it,
    and its error names the extra so the failure is actionable rather than mysterious.
    """
    try:  # pragma: no cover - optional dependency
        import geopandas as gpd  # type: ignore[import-not-found]
        from shapely import wkt  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "geopandas and shapely are required for GeoDataFrames; install the 'spatial' extra "
            "(the contract, temporal and GeoJSON paths work without them)"
        ) from exc

    rows = []
    for feature in record.features:
        geometry = wkt.loads(feature.geometry.wkt) if feature.geometry else None
        rows.append(
            {
                "canonical_id": feature.canonical_id,
                "role": feature.role.value,
                "precision": feature.precision.value,
                "review_status": feature.review_status.value,
                "geometry": geometry,
            }
        )
    frame = gpd.GeoDataFrame(rows, geometry="geometry", crs=WGS84)  # pragma: no cover
    return frame  # pragma: no cover


def dump_geojson(record: SpatialRecord, path: str) -> str:
    """Write the FeatureCollection. GeoJSON is WGS84 by RFC 7946, so no other CRS is written here."""
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record.to_geojson(), handle, ensure_ascii=False, indent=2)
    return path


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
