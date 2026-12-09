"""Entry point for the spatial discursive-material strategy (#843): deterministic, offline, no model.

Four commands, in the order a reviewer runs them::

    python analytical_strategies/spatial_discursive_material_analysis/spatial_discursive_material_analysis.py \
        --settings analytical_strategies/spatial_discursive_material_analysis/settings.example.json --check
    ... --dry-run --references-jsonl places.jsonl
    ... --references-jsonl places.jsonl --out data/runs/sdma-2026-12-09 --export geopackage --export rdf
    ... --references-jsonl places.jsonl --out data/runs/sdma-2026-12-09 --export map

``--check`` validates the settings and reports which optional libraries are present. ``--dry-run`` reads, uses
the offline gazetteer only, calls no remote service and writes nothing. A real run requires
``analysis_enabled: true`` in the settings file. No prompt, model or API key is involved at any point, and the
default pipeline never imports this package.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from laclaugpt_data_analysis.geo.folium_map import build_map
from laclaugpt_data_analysis.geo.geocoding import GeocodingService
from laclaugpt_data_analysis.geo.models import (
    SpatialDataset,
    SpatialEdge,
    SpatialNode,
)
from laclaugpt_data_analysis.geo.settings import SpatialSettings

STRATEGY = "spatial_discursive_material_analysis"
VERSION = "0.1.0"
PACKAGE = Path(__file__).resolve().parent
CODEBOOK_PATH = PACKAGE / "codebook.json"
SETTINGS_PATH = PACKAGE / "settings.example.json"


def read_references(path: str | Path) -> list[dict]:
    """One place reference per line: canonical id, label, an evidenced role, and its evidence ids."""
    references: list[dict] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            references.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{number}: not JSON: {error}") from error
    return references


def build_dataset(
    references: list[dict],
    settings: SpatialSettings,
    service: GeocodingService,
) -> tuple[SpatialDataset, dict[str, int]]:
    """Geocode evidenced references into features, and keep every miss as a counted, unmapped node.

    The dataset is assembled even when nothing resolves: a node with no feature is still a node, and the count
    of unmapped nodes is the honest denominator for a map.
    """
    features = []
    nodes = {
        item["feature_id"]: SpatialNode(
            node_id=item["feature_id"], kind="location", label=item.get("label", "")
        )
        for item in references
    }
    edge_specs: list[dict] = []
    statuses: dict[str, int] = {}
    for item in references:
        for spec in item.get("edges", []):
            edge_specs.append(spec)
        outcome = service.resolve(
            item.get("label", ""),
            feature_id=item["feature_id"],
            role=item.get("role", "mention"),
            evidence=list(item.get("evidence", [])),
            sensitivity=item.get("sensitivity", "public"),
            source_url=item.get("source_url"),
        )
        statuses[outcome.status] = statuses.get(outcome.status, 0) + 1
        if outcome.feature is not None:
            features.append(outcome.feature)
            # A resolved node points at its feature; an unresolved one stays a node with no geometry, which is
            # what makes it countable in the missing-location report instead of invisible.
            nodes[item["feature_id"]] = nodes[item["feature_id"]].model_copy(
                update={"feature_id": outcome.feature.feature_id}
            )
    edges = [
        SpatialEdge(
            edge_id=spec["edge_id"],
            source=spec["source"],
            target=spec["target"],
            relation=spec["relation"],
            directed=bool(spec.get("directed", True)),
            evidence=list(spec.get("evidence", [])),
        )
        for spec in edge_specs
    ]
    dataset = SpatialDataset(
        project_id=settings.project_id or "unassigned",
        nodes=list(nodes.values()),
        features=features,
        edges=edges,
        metadata={
            "strategy": STRATEGY,
            "strategy_version": VERSION,
            "geocoding_provider": settings.geocoding.provider,
            "remote_geocoding": str(settings.geocoding.remote_allowed).lower(),
        },
    )
    dataset.validate_references()
    return dataset, dict(sorted(statuses.items()))


def export_all(
    dataset: SpatialDataset, settings: SpatialSettings, out: Path, exports: list[str]
) -> dict:
    """Write the requested artefacts and return a manifest a reviewer can check."""
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"outputs": [], "counts": dataset.missing_location_report()}
    if "geopackage" in exports or "geojson" in exports:
        from laclaugpt_data_analysis.geo.frames import (
            export_geojson,
            feature_records,
            to_geodataframe,
            write_geopackage,
        )

        frame = to_geodataframe(
            feature_records(dataset, include_restricted=True), crs=settings.crs.exchange
        )
        if "geopackage" in exports:
            path = write_geopackage(frame, out / "features.gpkg", layer="features")
            manifest["outputs"].append(str(path))
        if "geojson" in exports:
            path = export_geojson(frame, out / "features.geojson")
            manifest["outputs"].append(str(path))
    if "rdf" in exports:
        from laclaugpt_data_analysis.geo.rdf import dataset_to_graph

        graph = dataset_to_graph(
            dataset, base_uri=f"https://laclaugpt.example/{dataset.project_id}/"
        )
        path = out / "dataset.ttl"
        graph.serialize(destination=str(path), format="turtle")
        manifest["outputs"].append(str(path))
    if "map" in exports:
        view = build_map(dataset, settings)
        if view.map is None:
            manifest["map"] = {"rendered": False, "notes": view.notes}
        else:
            path = out / "map.html"
            view.map.save(str(path))
            manifest["outputs"].append(str(path))
            manifest["map"] = {"rendered": True, "notes": view.notes}
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--settings", required=True, help="path to a spatial settings JSON file")
    parser.add_argument(
        "--check", action="store_true", help="validate settings and report capabilities"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="read and count; never call a remote service"
    )
    parser.add_argument("--references-jsonl", help="one place reference per line")
    parser.add_argument("--out", help="output directory for exports")
    parser.add_argument(
        "--export",
        action="append",
        default=[],
        choices=["geopackage", "geojson", "rdf", "map"],
        help="repeatable export target",
    )
    arguments = parser.parse_args(argv)

    settings = SpatialSettings.load(arguments.settings)
    if arguments.check:
        report = {
            "strategy": STRATEGY,
            "version": VERSION,
            "settings": str(Path(arguments.settings)),
            "analysis_enabled": settings.analysis_enabled,
            "map_visible": settings.map_visible,
            "remote_geocoding": settings.geocoding.remote_allowed,
            "dependencies": settings.dependency_report(),
            "codebook": str(CODEBOOK_PATH),
        }
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0

    if not arguments.references_jsonl:
        parser.error("--references-jsonl is required unless --check is used")
    references = read_references(arguments.references_jsonl)

    if arguments.dry_run:
        offline = settings.model_copy(
            update={"geocoding": settings.geocoding.model_copy(update={"remote_allowed": False})}
        )
        service = GeocodingService.from_settings(offline.geocoding)
        dataset, statuses = build_dataset(references, offline, service)
        service.close()
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "references": len(references),
                    "statuses": statuses,
                    "counts": dataset.missing_location_report(),
                    "written": [],
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if not settings.analysis_enabled:
        print(
            "analysis_enabled is false in this settings file; nothing is computed.", file=sys.stderr
        )
        return 2
    if not arguments.out:
        parser.error("--out is required for a real run")

    service = GeocodingService.from_settings(settings.geocoding)
    try:
        dataset, statuses = build_dataset(references, settings, service)
    finally:
        service.close()
    manifest = export_all(dataset, settings, Path(arguments.out), arguments.export)
    manifest["statuses"] = statuses
    manifest["references"] = len(references)
    (Path(arguments.out) / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
