"""PySAL interfaces: spatial weights and a smoke-test Moran's I, no substantive inference.

The issue asks for "optional spatial weights and ESDA capability; provide smoke tests and documented
interfaces, not empirical analyses yet". This module is therefore deliberately thin. It exposes three weight
constructors and one global autocorrelation measure so that a later analysis has a tested handle, and it refuses
the two shortcuts that make spatial statistics dishonest:

* a distance band in degrees is refused, because a degree of longitude is not a distance;
* an island (a unit with no neighbour) is reported, not silently dropped — dropping islands changes the
  neighbourhood structure, and with it the statistic.

Nothing here decides what a cluster means. A hot spot of mentions is not a political articulation, and the
modifiable areal unit problem stays a limitation of the study design, not of the estimator.
"""

from __future__ import annotations

from typing import Any

from .frames import require_projected


class MissingSpatialDependency(RuntimeError):
    """libpysal or esda is not installed in this environment."""


def _require(module: str) -> Any:
    try:
        import importlib

        return importlib.import_module(module)
    except ImportError as error:  # pragma: no cover - depends on the environment
        raise MissingSpatialDependency(
            f"{module} is not installed; pip install -e '.[geo]'"
        ) from error


def _with_index(frame: Any, ids: str) -> Any:
    if ids not in frame.columns:
        raise ValueError(f"the frame has no {ids!r} column to use as stable weights ids")
    if ids in frame.index.names:
        return frame
    return frame.set_index(ids, drop=False)


def queen_contiguity(frame: Any, *, ids: str = "feature_id") -> Any:
    """Queen contiguity: two polygons share a vertex or an edge.

    Only meaningful for areal units. A point layer has no contiguity, and asking for it is a design error, so
    the frame's geometry type is checked.
    """
    libpysal = _require("libpysal")
    kinds = {str(kind) for kind in frame.geom_type.unique()}
    if not kinds <= {"Polygon", "MultiPolygon"}:
        raise ValueError(f"queen contiguity needs polygons, not {sorted(kinds)}")
    return libpysal.weights.Queen.from_dataframe(_with_index(frame, ids), use_index=True)


def knn_weights(frame: Any, *, k: int = 4, ids: str = "feature_id") -> Any:
    """k nearest neighbours on a metric plane; the frame must already be projected."""
    libpysal = _require("libpysal")
    if k < 1:
        raise ValueError("k must be at least 1")
    require_projected(frame)
    return libpysal.weights.KNN.from_dataframe(_with_index(frame, ids), k=k, use_index=True)


def distance_band(frame: Any, *, threshold: float, ids: str = "feature_id") -> Any:
    """Fixed-distance band in the frame's units. Refuses a geographic CRS and a non-positive threshold."""
    libpysal = _require("libpysal")
    if threshold <= 0:
        raise ValueError("a distance threshold must be positive")
    require_projected(frame)
    return libpysal.weights.DistanceBand.from_dataframe(
        _with_index(frame, ids), threshold=threshold, binary=True, use_index=True
    )


def describe(weights: Any, *, name: str = "weights") -> dict[str, Any]:
    """The report a methods section needs: size, connectivity, and which units are islands."""
    neighbours = {str(key): len(value) for key, value in weights.neighbors.items()}
    islands = sorted(key for key, count in neighbours.items() if count == 0)
    mean_neighbours = sum(neighbours.values()) / len(neighbours) if neighbours else 0.0
    return {
        "name": name,
        "n": int(weights.n),
        "islands": islands,
        "n_islands": len(islands),
        "mean_neighbours": round(mean_neighbours, 3),
        "transform": getattr(weights, "transform", None) or "none",
    }


def morans_i(
    frame: Any,
    values: Any,
    *,
    weights: Any | None = None,
    ids: str = "feature_id",
    permutations: int = 999,
    transform: str = "r",
) -> dict[str, Any]:
    """Global Moran's I with permutation inference, as a smoke test rather than a finding.

    ``p_sim`` is a permutation pseudo p-value, not a hypothesis test of a theory. The result records the
    transformation, the island count and the permutation count so it can be reported honestly. The
    transformation is set on the weights object you pass in — a standardisation is part of the statistic, not a
    rendering choice, so it travels with the weights rather than with this call.
    """
    esda = _require("esda")
    import numpy as np

    if weights is None:
        weights = queen_contiguity(frame, ids=ids)
    weights.transform = transform
    series = np.asarray(values, dtype=float)
    if series.shape[0] != weights.n:
        raise ValueError(f"{series.shape[0]} values for {weights.n} spatial units")
    try:
        statistic = esda.Moran(series, weights, permutations=permutations, seed=12345)
    except TypeError:  # pragma: no cover - older esda without the seed keyword
        statistic = esda.Moran(series, weights, permutations=permutations)
    return {
        "measure": "morans_i",
        "I": round(float(statistic.I), 6),
        "expected_I": round(float(statistic.EI), 6),
        "p_sim": float(statistic.p_sim),
        "permutations": int(permutations),
        "transform": transform,
        "n": int(weights.n),
        "islands": describe(weights)["islands"],
        "interpretation": "exploratory; a value is not a substantive finding on its own",
    }


__all__ = [
    "MissingSpatialDependency",
    "describe",
    "distance_band",
    "knn_weights",
    "morans_i",
    "queen_contiguity",
]
