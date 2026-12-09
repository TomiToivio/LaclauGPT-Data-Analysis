"""A read-only GeoPackage interface for QGIS, implemented on the SQLite it already is.

A GeoPackage is an SQLite database with conventions. That means the catalogue — which layers exist, which
geometry column each uses, which CRS the file declares, how many features it holds, what its extent is — can be
read with the standard library, on a machine with no GDAL, no QGIS and no geopandas. QGIS itself then opens the
same file read-only; this module never writes to it, and opens the connection with ``mode=ro`` plus
``PRAGMA query_only`` so a mistake in a caller cannot rewrite a research file.

The authoritative store stays where it is. This is a view for inspection and for QGIS import; it is not a new
database service and it does not become one.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class GeoPackageError(RuntimeError):
    """The file is missing, is not a GeoPackage, or the layer is unknown."""


@dataclass(frozen=True)
class LayerInfo:
    name: str
    geometry_column: str
    geometry_type: str
    srs_id: int
    crs: str
    feature_count: int
    extent: tuple[float, float, float, float] | None
    columns: tuple[str, ...]


class GeoPackageReader:
    """Read-only catalogue and sample reader over one ``.gpkg`` file."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise GeoPackageError(f"no GeoPackage at {self.path}")
        self._connection = sqlite3.connect(
            f"file:{self.path}?mode=ro", uri=True, check_same_thread=False
        )
        self._connection.execute("PRAGMA query_only = ON")
        if not self._has_table("gpkg_contents"):
            self._connection.close()
            raise GeoPackageError(f"{self.path} is not a GeoPackage (no gpkg_contents table)")

    def _has_table(self, name: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
        ).fetchone()
        return row is not None

    @staticmethod
    def _quoted(name: str) -> str:
        """A layer name is an SQL identifier: double any quote rather than trusting the file."""
        return '"' + name.replace('"', '""') + '"'

    def _geometry_columns(self) -> dict[str, tuple[str, str, int]]:
        rows = self._connection.execute(
            "SELECT table_name, column_name, geometry_type_name, srs_id FROM gpkg_geometry_columns"
        ).fetchall()
        return {row[0]: (row[1], row[2], int(row[3])) for row in rows}

    def _crs(self, srs_id: int) -> str:
        row = self._connection.execute(
            "SELECT organization, organization_coordsys_id FROM gpkg_spatial_ref_sys WHERE srs_id = ?",
            (srs_id,),
        ).fetchone()
        if row is None:
            return f"SRID:{srs_id}"
        organization, code = row
        if str(organization).upper() == "EPSG":
            return f"EPSG:{code}"
        if str(organization).upper() in {"NONE", "UNDEFINED"}:
            return f"SRID:{srs_id}"
        return f"{organization}:{code}"

    def layers(self) -> list[str]:
        return [
            row[0]
            for row in self._connection.execute(
                "SELECT table_name FROM gpkg_contents WHERE data_type = 'features' ORDER BY table_name"
            ).fetchall()
        ]

    def describe(self, layer: str) -> LayerInfo:
        geometry = self._geometry_columns()
        if layer not in geometry:
            raise GeoPackageError(
                f"{layer!r} is not a feature layer; available: {sorted(geometry) or 'none'}"
            )
        column, geometry_type, srs_id = geometry[layer]
        count = int(self._connection.execute(f'SELECT COUNT(*) FROM "{layer}"').fetchone()[0])
        extent_row = self._connection.execute(
            "SELECT min_x, min_y, max_x, max_y FROM gpkg_contents WHERE table_name = ?", (layer,)
        ).fetchone()
        extent = (
            (float(extent_row[0]), float(extent_row[1]), float(extent_row[2]), float(extent_row[3]))
            if extent_row and extent_row[0] is not None
            else None
        )
        columns = tuple(
            row[1]
            for row in self._connection.execute(
                f"PRAGMA table_info({self._quoted(layer)})"
            ).fetchall()
        )
        return LayerInfo(
            name=layer,
            geometry_column=column,
            geometry_type=geometry_type,
            srs_id=srs_id,
            crs=self._crs(srs_id),
            feature_count=count,
            extent=extent,
            columns=columns,
        )

    def sample(self, layer: str, *, limit: int = 5) -> list[dict[str, Any]]:
        """Attribute rows without geometry, for a quick identity check in a review session."""
        info = self.describe(layer)
        attributes = [name for name in info.columns if name != info.geometry_column]
        if not attributes:
            return []
        columns = ", ".join(f'"{name}"' for name in attributes)
        query = f"SELECT {columns} FROM {self._quoted(layer)} LIMIT ?"
        cursor = self._connection.execute(query, (max(1, limit),))
        return [dict(zip(attributes, row, strict=True)) for row in cursor.fetchall()]

    def catalogue(self) -> list[dict[str, Any]]:
        return [
            {
                "layer": info.name,
                "geometry_type": info.geometry_type,
                "crs": info.crs,
                "features": info.feature_count,
                "extent": list(info.extent) if info.extent else None,
                "columns": list(info.columns),
            }
            for info in (self.describe(layer) for layer in self.layers())
        ]

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> GeoPackageReader:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def describe_geopackage(path: str | Path) -> dict[str, Any]:
    """One call for a review note: the file, its layers and their CRS."""
    with GeoPackageReader(path) as reader:
        return {"path": str(Path(path)), "layers": reader.catalogue()}


__all__ = ["GeoPackageError", "GeoPackageReader", "LayerInfo", "describe_geopackage"]
