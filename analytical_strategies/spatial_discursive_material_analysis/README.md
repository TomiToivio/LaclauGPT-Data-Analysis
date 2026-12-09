# Spatial discursive-material analysis (Stage 3, optional)

A map of a discourse is a statement about the world, and the statement is the researcher's. This strategy adds the
infrastructure for making it honestly: geocoding that can refuse, geographical frames with an explicit CRS,
GeoSPARQL and OWL-Time export, optional PySAL weights, a street-network adapter kept strictly separate from the
assemblage graph, a read-only GeoPackage interface for QGIS, and a Folium coordinate layer that draws only what
is already authorised.

Nothing here runs by default. The shipped `settings.example.json` has `analysis_enabled: false`, the default
pipeline does not import the package, and no empirical layer — protests, data centres, AI incidents, situated
discourse — has been selected. Those are candidate examples in issue #843, not an authorisation to collect,
classify or populate them.

## Theory

The anchor is Nico Carpentier's **discursive-material knot**: an articulation holds together people, signs,
bodies, devices and institutions, and those arrangements also constrain what can be said and done. A map is one
projection of such an arrangement onto a coordinate system, chosen because a research question is about
where. It is not the arrangement.

Manuel DeLanda's **assemblage theory** supplies the vocabulary the models follow: heterogeneous components,
relations of exteriority (a component can leave and act elsewhere), and capacities that emerge from a
composition rather than from its parts. Two consequences matter for code. A component's membership and a
location's validity are dated, so features carry `valid_from`/`valid_to` and events carry an extent. And a
relation is asserted by a researcher with evidence, so an edge without a geometry is `schematic` — visible as a
connection, never as a road.

The reading route the repository already documents — Spinoza, Deleuze and Guattari, Hardt and Negri, DeLanda —
also supplies the political stake. Hardt and Negri's multitude is organised from below and across singularities;
a map that silently drops the nodes it cannot locate reproduces the sovereign view the project argues against.
Hence the rule that an unresolved node stays in the graph and is counted.

## References

- Nico Carpentier, *The Discursive-Material Knot: Cyprus in Conflict and Community Media Participation*
  (Peter Lang, 2017), introduction and theoretical platform.
- Manuel DeLanda, *Assemblage Theory* (Edinburgh University Press, 2016), introduction and ch. 1.
- Michael Hardt and Antonio Negri, *Empire* (Harvard University Press, 2000) and *Multitude* (2004).
- Sergio Rey, Dani Arribas-Bel and Levi Wolf, *Geographic Data Science with Python*,
  <https://geographicdata.science/book/> — chapters 3–7 and 9–12 for spatial data, weights, choropleths,
  autocorrelation and regionalisation.
- Edzer Pebesma and Roger Bivand, *Spatial Data Science: With Applications in R* (CRC Press, 2023) for the
  CRS and geometry reasoning that is language-independent.
- OGC, *GeoSPARQL 1.1* (2024) for `geo:Feature`, `geo:hasGeometry`, `geo:asWKT` and the CRS in the literal.
- W3C, *Time Ontology in OWL* (2022) for instants, intervals and open-ended processes.
- OSM Nominatim usage policy, <https://operations.osmfoundation.org/policies/nominatim/> — the reason a remote
  adapter is identified, rate-limited and off by default.
- Waldo Tobler's first law and the modifiable areal unit problem (Openshaw, 1984) as the standing caution
  behind every aggregate in this layer.

## What it reads

Only material the analysis layer already produced:

1. **Stage 0 place mentions** — `GPE`, `LOC` and `FAC` entities from the existing spaCy layer
   (`analysis/spacy_backend.py`), with their surface form, offsets and source revision. `PERSON`, `ORG` and
   `NORP` are not places and are not promoted.
2. **Canonical entity ids** — from the Stage 0 layer (#841: `stage0.entities.EntityRegistry` / `match_entities`)
   and the entity-resolution work behind it (#273, #266, #160), through a duck-typed `EntityResolver` or the
   `Stage0Resolver` adapter. An ambiguous name returns several ids and stays unresolved; the choice is a
   research decision.
3. **Place references** — a JSONL file, one reference per line, used by the entry point:
   `{"feature_id", "label", "role", "evidence": [...], "source_url", "sensitivity", "edges": [...]}`.
4. **Edges** — declared by the researcher with a relation type and evidence. The strategy never infers an edge
   from proximity, co-occurrence or a shared coordinate.

It reads no TOMI-LOCKED module, writes nothing into `laclaugpt/step_*` or `multimodality/`, and never rewrites a
canonical record.

## Output schema

| Artefact | Content |
| --- | --- |
| `SpatialFeature` | `feature_id`, `label`, `role`, optional `Geometry` (WKT + EPSG code), `precision`, `review_status`, `sensitivity`, `evidence`, `candidates`, `provider`, `provider_version`, `valid_from`/`valid_to` |
| `TemporalExtent` | `kind` (`instant`/`interval`/`ongoing`/`unknown`), `start`, `end`, `precision`, `timezone`, `original_text` |
| `SpatialEvent` | `event_id`, `label`, `temporal`, optional `location_id` |
| `SpatialEdge` | `edge_id`, `source`, `target`, `relation`, `directed`, optional `Geometry`, `schematic` property |
| `SpatialNode` | `node_id`, `kind`, optional `feature_id` |
| `SpatialDataset` | nodes, features, events, edges, `missing_location_report()` |

Exports: GeoPackage and GeoJSON (GeoPandas, exchange CRS WGS84), Turtle (GeoSPARQL + OWL-Time), and a standalone
HTML map (Folium). The GeoPackage round trip is checked for CRS and WKT identity rather than assumed.

## Settings and codebook

`settings.example.json` carries two independent switches and one privacy gate:

- `analysis_enabled` (default `false`) — may the strategy compute anything?
- `map_visible` (default `true`) — may an authorised reader see the coordinate layer? A project with geodata on
  file gets a map even while the analysis is off.
- `geocoding.remote_allowed` (default `false`) — nothing leaves the machine. A restricted feature is refused by
  the service even when remote geocoding is enabled, because a place name from a sealed document is itself
  material.

Other keys: `geocoding.provider` (`offline_gazetteer` or `nominatim`), `geocoding.cache_path` (SQLite under
`data/`), `min_interval_seconds`, `max_retries`, `map.tiles` (a tile URL is a third-party request per view, so it
is `null` by default), `map.include_restricted`, `crs.exchange`, `crs.distance`. Unknown keys are rejected: a typo
must fail rather than leave a default in place.

`codebook.json` holds the location roles, the precision ladder, the temporal kinds and the (deliberately small)
cue table used to propose a role. It is data, not code: a researcher edits the cue table, and every cue match
yields a *proposed* role at confidence 0.5 that requires review.

## Execution

```bash
python analytical_strategies/spatial_discursive_material_analysis/spatial_discursive_material_analysis.py \
    --settings analytical_strategies/spatial_discursive_material_analysis/settings.example.json --check

python .../spatial_discursive_material_analysis.py --settings my-settings.json \
    --dry-run --references-jsonl places.jsonl

python .../spatial_discursive_material_analysis.py --settings my-settings.json \
    --references-jsonl places.jsonl --out data/runs/sdma-2026-12-09 \
    --export geopackage --export rdf --export map
```

`--check` validates the settings and reports which optional libraries are present. `--dry-run` reads, uses the
offline gazetteer only, calls no remote service and writes nothing. A real run requires `analysis_enabled: true`
and writes a `manifest.json` next to the artefacts.

## Limitations

- **Sampling bias.** The corpus is not a sample of places; it is a sample of documents that mention places.
  Coverage follows sourcing, language and platform, and a map of mentions is a map of the collection frame.
- **MAUP.** Any aggregate is sensitive to the areal units chosen. Constituencies, municipalities, NUTS regions
  and a hex grid give different answers from the same points; the unit is part of the finding.
- **Ecological fallacy.** A pattern over areas says nothing about individuals inside them, and a dense cluster
  of mentions is not a dense cluster of anything else.
- **Geocoder bias.** OSM and gazetteer coverage is uneven across countries, languages and rural areas; a miss is
  often about the gazetteer, not about the world. That is why a miss is counted rather than dropped.
- **Co-location is not articulation.** Two nodes at one coordinate may share a building and nothing else. The
  strategy provides no proximity-based edge and refuses one.
- **No substantive inference yet.** Spatial weights and a Moran's I smoke test exist so a later analysis has a
  tested handle. No cluster, hot spot or regression in this strategy is a finding, and none is computed
  automatically.
- **Time is coarse.** `original_text` preserves "since 2019" as written; precision and timezone are recorded
  where known, and an undated event is displayed separately rather than placed at the publication date.

## Human validation

The researcher decides, and the code records the decision rather than making it:

1. Approve or reject every resolved feature (`review_status`); a coordinate with no evidence is refused by the
   model, not merely discouraged.
2. Resolve each `ambiguous` outcome by choosing a candidate; until then the feature has no geometry.
3. Confirm each role assignment. A cue match is a proposal at confidence 0.5 and may be wrong in metaphor or
   reported speech.
4. Confirm the areal unit and the metric CRS before any distance or aggregate is reported.
5. Keep the `missing_location_report()` counts in the methods section: located, unlocated, restricted, schematic.

This strategy is **human-in-the-loop**: code, documentation, configs and tests are edited collectively by Tomi
Toivio + LaclauGPT + Language + Internet, while scientific decisions and manuscript authorship remain with the
researcher. The strategy is **disabled by default**, performs no scraping, extracts no events automatically and
deploys nothing.

LaclauGPT
