"""Settings for the spatial strategy: two independent switches, and no silent remote request.

The issue asks for two booleans that answer two different questions, and keeping them separate is the whole
point:

``analysis_enabled``
    May the strategy compute anything? Default **false**. A project that has geodata on file still gets a map.

``map_visible``
    May an authorised reader see the coordinate layer? Default **true**, because refusing to *display*
    authorised geodata while refusing to *analyse* it would hide the evidence the researcher already holds.

Geocoding is separately gated by ``geocoding.remote_allowed`` (default **false**), because sending a party name
from a restricted document to a public geocoder is a disclosure, not a lookup error. Unknown keys are rejected:
a typo in ``remote_alowed`` must fail loudly instead of quietly leaving the default in place.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GeocodingProvider = Literal["offline_gazetteer", "nominatim"]


class GeocodingSettings(BaseModel):
    """Offline-first geocoding. A remote provider is opt-in, identified and rate-limited."""

    model_config = ConfigDict(extra="forbid")

    provider: GeocodingProvider = "offline_gazetteer"
    #: Nothing leaves the machine unless a human sets this. It is not implied by choosing a remote provider.
    remote_allowed: bool = False
    gazetteer_path: str | None = None
    cache_path: str = "data/cache/geocoding.sqlite3"
    #: Nominatim's usage policy requires a real identifier for the application. A blank agent is refused.
    user_agent: str = (
        "LaclauGPT spatial analysis (research; +https://github.com/TomiToivio/LaclauGPT)"
    )
    min_interval_seconds: float = Field(default=1.0, ge=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    timeout_seconds: float = Field(default=10.0, gt=0.0)

    @field_validator("cache_path")
    @classmethod
    def _runtime_cache(cls, value: str) -> str:
        """The cache is runtime state: conventionally under ``data/``, never inside the package or in Git."""
        text = value.strip()
        if not text:
            raise ValueError("a geocoding cache path is required")
        return text

    @model_validator(mode="after")
    def _remote_needs_identity(self) -> GeocodingSettings:
        if self.provider == "nominatim" and not self.user_agent.strip():
            raise ValueError("a remote geocoder needs an identifying user agent")
        return self


class MapSettings(BaseModel):
    """What the coordinate layer may contain and what it may fetch."""

    model_config = ConfigDict(extra="forbid")

    #: A tile URL means a browser request to a third party for every view. Off by default.
    tiles: str | None = None
    include_restricted: bool = False
    #: Year-bucket layers are local HTML. A slider that pulls JavaScript from a CDN is a remote asset.
    timeline_layers: bool = True
    remote_assets: bool = False
    max_features_without_tiles: int = Field(default=5000, ge=1)


class CRSSettings(BaseModel):
    """Exchange in WGS84; measure distance and area in a projected CRS chosen deliberately."""

    model_config = ConfigDict(extra="forbid")

    exchange: str = "EPSG:4326"
    #: Default metric CRS for Finnish material (ETRS-TM35FIN, metres). Another study sets its own.
    distance: str = "EPSG:3067"

    @field_validator("exchange", "distance")
    @classmethod
    def _epsg_only(cls, value: str) -> str:
        text = value.strip().upper()
        if not text.startswith("EPSG:") or not text[5:].isdigit():
            raise ValueError("express a CRS as an explicit EPSG code")
        return text


class SpatialSettings(BaseModel):
    """One settings file per project, disabled by default, safe to commit."""

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["spatial_discursive_material_analysis"] = (
        "spatial_discursive_material_analysis"
    )
    project_id: str = ""
    analysis_enabled: bool = False
    map_visible: bool = True
    geocoding: GeocodingSettings = Field(default_factory=GeocodingSettings)
    map: MapSettings = Field(default_factory=MapSettings)
    crs: CRSSettings = Field(default_factory=CRSSettings)

    @model_validator(mode="after")
    def _enabled_needs_a_project(self) -> SpatialSettings:
        if self.analysis_enabled and not self.project_id.strip():
            raise ValueError(
                "analysis_enabled requires an explicit project_id; the scope is not guessable"
            )
        return self

    @classmethod
    def load(cls, path: str | Path) -> SpatialSettings:
        import json

        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.model_validate(payload)

    def dependency_report(self) -> dict[str, bool]:
        """Which optional libraries are present. A missing one disables a capability, never the core."""
        from importlib.util import find_spec

        return {
            name: find_spec(module) is not None
            for name, module in {
                "geopandas": "geopandas",
                "shapely": "shapely",
                "pyproj": "pyproj",
                "folium": "folium",
                "geopy": "geopy",
                "libpysal": "libpysal",
                "esda": "esda",
                "osmnx": "osmnx",
                "rdflib": "rdflib",
            }.items()
        }


__all__ = [
    "CRSSettings",
    "GeocodingProvider",
    "GeocodingSettings",
    "MapSettings",
    "SpatialSettings",
]
