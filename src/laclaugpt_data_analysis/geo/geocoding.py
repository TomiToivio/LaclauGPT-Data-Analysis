"""Geocoding as an adapter that is allowed to say no.

Three failures are more important here than the successful case.

**Disclosure.** A place name lifted from a restricted document is itself research material. A remote geocoder
is opt-in (``remote_allowed``), refuses restricted input outright, and names itself in every result so a reader
can see where a coordinate came from.

**Ambiguity.** A gazetteer that answers "Helsinki" with two countries has not answered. Multiple candidates are
returned as alternatives, the feature keeps no geometry, and the status is ``ambiguous`` until a reviewer picks
one. There is no "first hit wins" path, because the first hit is how a paper ends up placing a Finnish ministry
in Illinois.

**Abstention.** A miss is ``unresolved`` or ``abstained``, never a nearest guess and never a coarse centroid
presented as a location. The caller stores the failure, so the map can count it.

The cache is a SQLite file under the runtime tree, keyed by a hash of provider, provider version and the
normalised query, so re-running a study never repeats a remote request.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from .models import Geometry, LocationCandidate, LocationPrecision, LocationRole, SpatialFeature
from .settings import GeocodingSettings

GeocodeStatus = Literal[
    "resolved",
    "ambiguous",
    "unresolved",
    "abstained",
    "refused_restricted",
    "provider_error",
]

#: A short list of the classes a geocoder uses, mapped onto the precision ladder in the codebook. Anything not
#: listed stays ``unknown``: an unmapped class is not evidence of a precise point.
_CLASS_PRECISION: dict[str, LocationPrecision] = {
    "building": "exact",
    "house": "exact",
    "road": "street",
    "highway": "street",
    "city": "locality",
    "town": "locality",
    "village": "locality",
    "municipality": "locality",
    "administrative": "region",
    "state": "region",
    "county": "region",
    "country": "country",
    "continent": "coarse",
}


def normalise_label(label: str) -> str:
    """Case-, width- and punctuation-insensitive form used for indexing and cache keys."""
    text = unicodedata.normalize("NFKC", label).strip().casefold()
    text = "".join(
        character if character.isalnum() or character in " -'." else " " for character in text
    )
    return " ".join(text.split())


class GeocodeOutcome(BaseModel):
    """What one resolution attempt produced, including why it produced nothing."""

    status: GeocodeStatus
    label: str
    feature: SpatialFeature | None = None
    candidates: list[LocationCandidate] = Field(default_factory=list)
    reason: str = ""
    provider: str = ""

    @property
    def is_resolved(self) -> bool:
        return self.status == "resolved" and self.feature is not None


class GeocoderError(RuntimeError):
    """The provider answered with an error. Retried by the adapter, then reported, never swallowed."""


class GeocoderUnavailable(RuntimeError):
    """The provider's client library is not installed or not configured."""


class Geocoder(Protocol):
    name: str
    version: str

    def geocode(self, query: str) -> list[LocationCandidate]: ...


@dataclass(frozen=True)
class GazetteerEntry:
    label: str
    lon: float
    lat: float
    precision: LocationPrecision
    country: str = ""
    feature_id: str = ""


class Gazetteer:
    """An offline name index, built from a JSON file the researcher controls.

    The file is a list of ``{"label", "aliases", "lon", "lat", "precision", "country", "feature_id"}`` records.
    It is the only geocoder that runs with ``remote_allowed: false``, and it is exact-match only: no fuzzy
    matching, because a fuzzy match on a place name is a guess dressed as a lookup.
    """

    def __init__(self, entries: dict[str, list[GazetteerEntry]] | None = None) -> None:
        self._entries = entries or {}

    @classmethod
    def from_json(cls, path: str | Path) -> Gazetteer:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        records = payload.get("places", payload) if isinstance(payload, dict) else payload
        index: dict[str, list[GazetteerEntry]] = {}
        for record in records:
            entry = GazetteerEntry(
                label=record["label"],
                lon=float(record["lon"]),
                lat=float(record["lat"]),
                precision=record.get("precision", "unknown"),
                country=record.get("country", ""),
                feature_id=record.get("feature_id", ""),
            )
            for name in [record["label"], *record.get("aliases", [])]:
                index.setdefault(normalise_label(name), []).append(entry)
        return cls(index)

    def lookup(self, label: str) -> list[LocationCandidate]:
        entries = self._entries.get(normalise_label(label), [])
        return [
            LocationCandidate(
                lon=entry.lon,
                lat=entry.lat,
                label=entry.label,
                precision=entry.precision,
                provider="offline_gazetteer",
                provider_version="file",
            )
            for entry in entries
        ]

    def __len__(self) -> int:
        return len(self._entries)


class GeocodeCache:
    """SQLite-backed memo of resolved candidates. One row per (provider, version, query hash)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS geocode_cache ("
            "key TEXT PRIMARY KEY, provider TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        self._connection.commit()

    @staticmethod
    def key(provider: str, version: str, label: str) -> str:
        return hashlib.sha256(f"{provider}|{version}|{normalise_label(label)}".encode()).hexdigest()

    def get(self, key: str) -> list[LocationCandidate] | None:
        row = self._connection.execute(
            "SELECT payload FROM geocode_cache WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        return [LocationCandidate.model_validate(item) for item in json.loads(row[0])]

    def put(self, key: str, provider: str, candidates: list[LocationCandidate]) -> None:
        self._connection.execute(
            "INSERT OR REPLACE INTO geocode_cache (key, provider, payload, created_at) VALUES (?, ?, ?, ?)",
            (
                key,
                provider,
                json.dumps([item.model_dump() for item in candidates], ensure_ascii=False),
                datetime.now(UTC).isoformat(),
            ),
        )
        self._connection.commit()

    def __len__(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM geocode_cache").fetchone()[0])

    def close(self) -> None:
        self._connection.close()


class NominatimGeocoder:
    """A remote adapter for OSM Nominatim through geopy: identified, rate-limited, retried, bounded.

    Constructed only when a human has set ``remote_allowed``; constructing it is not a request, but calling
    ``geocode`` is, so the service is the only caller.
    """

    name = "nominatim"
    version = "geopy-nominatim-1"

    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 10.0,
        min_interval_seconds: float = 1.0,
        max_retries: int = 2,
        limit: int = 5,
    ) -> None:
        try:
            from geopy.geocoders import Nominatim
        except ImportError as error:  # pragma: no cover - exercised only without the extra
            raise GeocoderUnavailable(
                "geopy is not installed; install the optional extra: pip install -e '.[geo]'"
            ) from error
        self._client = Nominatim(user_agent=user_agent, timeout=timeout_seconds)
        self._min_interval = max(0.0, min_interval_seconds)
        self._max_retries = max(0, max_retries)
        self._limit = limit
        self._last_call = 0.0

    def geocode(self, query: str) -> list[LocationCandidate]:
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            wait = self._min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                self._last_call = time.monotonic()
                answer = self._client.geocode(query, exactly_one=False, limit=self._limit)
            except Exception as error:  # noqa: BLE001 - provider exceptions vary by version
                last_error = error
                time.sleep(min(2.0**attempt, 8.0))
                continue
            if not answer:
                return []
            return [self._candidate(item) for item in answer]
        raise GeocoderError(
            f"nominatim failed after {self._max_retries + 1} attempts: {last_error}"
        )

    def _candidate(self, item: object) -> LocationCandidate:
        raw = getattr(item, "raw", {}) or {}
        kind = str(raw.get("class", "")) or str(raw.get("type", ""))
        return LocationCandidate(
            lon=float(item.longitude),
            lat=float(item.latitude),
            label=str(getattr(item, "address", "") or ""),
            precision=_CLASS_PRECISION.get(kind, "unknown"),
            provider=self.name,
            provider_version=self.version,
            reason=f"osm_class={kind}" if kind else "",
        )


class GeocodingService:
    """Gazetteer, then cache, then (only if permitted) the network; ambiguity abstains at every step."""

    def __init__(
        self,
        settings: GeocodingSettings,
        *,
        gazetteer: Gazetteer | None = None,
        cache: GeocodeCache | None = None,
        remote: Geocoder | None = None,
    ) -> None:
        self._settings = settings
        self._gazetteer = gazetteer
        self._cache = cache
        self._remote = remote

    @classmethod
    def from_settings(
        cls, settings: GeocodingSettings, *, remote: Geocoder | None = None
    ) -> GeocodingService:
        gazetteer = (
            Gazetteer.from_json(settings.gazetteer_path) if settings.gazetteer_path else None
        )
        cache = GeocodeCache(settings.cache_path)
        if remote is None and settings.remote_allowed and settings.provider == "nominatim":
            remote = NominatimGeocoder(
                user_agent=settings.user_agent,
                timeout_seconds=settings.timeout_seconds,
                min_interval_seconds=settings.min_interval_seconds,
                max_retries=settings.max_retries,
            )
        return cls(settings, gazetteer=gazetteer, cache=cache, remote=remote)

    @property
    def remote_enabled(self) -> bool:
        return self._settings.remote_allowed and self._remote is not None

    def resolve(
        self,
        label: str,
        *,
        feature_id: str,
        role: LocationRole = "mention",
        evidence: list[str] | None = None,
        sensitivity: str = "public",
        source_url: str | None = None,
    ) -> GeocodeOutcome:
        """Resolve one name for one canonical feature, or explain why it did not."""
        evidence = list(evidence or [])
        if not feature_id.strip() or not label.strip():
            return GeocodeOutcome(
                status="unresolved", label=label, reason="a feature id and a label are required"
            )
        if sensitivity == "restricted" and self._settings.remote_allowed:
            return GeocodeOutcome(
                status="refused_restricted",
                label=label,
                reason="restricted material is never sent to a remote geocoder",
            )

        if self._gazetteer is not None:
            offline = self._gazetteer.lookup(label)
            if offline:
                return self._decide(offline, label, feature_id, role, evidence, source_url)

        provider = self._remote.name if self._remote is not None else "offline_gazetteer"
        version = self._remote.version if self._remote is not None else "file"
        key = GeocodeCache.key(provider, version, label)
        if self._cache is not None:
            cached = self._cache.get(key)
            if cached:
                return self._decide(cached, label, feature_id, role, evidence, source_url)

        if not self._settings.remote_allowed or self._remote is None:
            return GeocodeOutcome(
                status="abstained",
                label=label,
                reason="remote geocoding is not allowed and the offline gazetteer did not answer",
            )

        try:
            candidates = self._remote.geocode(label)
        except GeocoderError as error:
            return GeocodeOutcome(
                status="provider_error", label=label, provider=provider, reason=str(error)
            )
        if not candidates:
            return GeocodeOutcome(
                status="unresolved",
                label=label,
                provider=provider,
                reason="the provider found no match",
            )
        if self._cache is not None:
            self._cache.put(key, provider, candidates)
        return self._decide(candidates, label, feature_id, role, evidence, source_url)

    def _decide(
        self,
        candidates: list[LocationCandidate],
        label: str,
        feature_id: str,
        role: LocationRole,
        evidence: list[str],
        source_url: str | None,
    ) -> GeocodeOutcome:
        provider = candidates[0].provider
        if len(candidates) > 1:
            countries = {candidate.label.split(",")[-1].strip() for candidate in candidates}
            return GeocodeOutcome(
                status="ambiguous",
                label=label,
                candidates=candidates,
                provider=provider,
                reason=(
                    f"{len(candidates)} candidates"
                    + (f" across {len(countries)} labels" if len(countries) > 1 else "")
                    + "; a reviewer must choose before the feature is mapped"
                ),
            )
        chosen = candidates[0]
        feature = SpatialFeature(
            feature_id=feature_id,
            label=label,
            role=role,
            geometry=Geometry(
                wkt=f"POINT ({chosen.lon} {chosen.lat})",
                crs="EPSG:4326",
                geometry_type="Point",
            ),
            precision=chosen.precision,
            review_status="proposed",
            evidence=evidence,
            source_url=source_url,
            provider=chosen.provider,
            provider_version=chosen.provider_version,
            retrieved_at=datetime.now(UTC),
        )
        return GeocodeOutcome(
            status="resolved",
            label=label,
            feature=feature,
            candidates=candidates,
            provider=provider,
        )

    def close(self) -> None:
        if self._cache is not None:
            self._cache.close()


__all__ = [
    "Gazetteer",
    "GeocodeCache",
    "GeocodeOutcome",
    "GeocodeStatus",
    "Geocoder",
    "GeocoderError",
    "GeocoderUnavailable",
    "GeocodingService",
    "NominatimGeocoder",
    "normalise_label",
]
