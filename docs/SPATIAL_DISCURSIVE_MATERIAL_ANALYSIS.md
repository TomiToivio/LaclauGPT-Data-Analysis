# Spatial discursive-material analysis: method note and limits (#843)

This note records what the optional spatial strategy does, and — more importantly — what a map produced with it
cannot be asked to say. The implementation is `src/laclaugpt_data_analysis/geo/`; the researcher-facing package
with its theory, settings and codebook is
`analytical_strategies/spatial_discursive_material_analysis/`.

The strategy is **disabled by default**. It reads completed analysis outputs only, imports no TOMI-LOCKED core,
adds no mandatory database service, and performs no scraping, event extraction or empirical classification. The
empirical layers named in the issue — protests, data centres, AI incidents, geographically situated discourse —
are candidate examples, not an authorisation to populate them.

## What exists

| Module | Responsibility | Optional library |
| --- | --- | --- |
| `geo/models.py` | `SpatialFeature`, `SpatialEvent`, `SpatialEdge`, `SpatialNode`, `TemporalExtent`, `SpatialDataset`; a coordinate without evidence is refused | pydantic only |
| `geo/settings.py` | two independent switches (`analysis_enabled`, `map_visible`), a remote-geocoding gate, unknown keys rejected | pydantic only |
| `geo/geocoding.py` | geopy/Nominatim adapter, offline gazetteer, SQLite cache, abstention and ambiguity | geopy (remote only) |
| `geo/mentions.py` | GPE/LOC/FAC spans and Stage 0 registry matches → evidenced roles → canonical ids; ambiguity stays unresolved | none |
| `geo/frames.py` | GeoJSON/GeoPackage export, explicit projection, round-trip identity check | geopandas, shapely |
| `geo/rdf.py` | GeoSPARQL `geo:Feature`/`geo:hasGeometry`/`geo:asWKT` and OWL-Time instants, intervals, ongoing processes | rdflib |
| `geo/weights.py` | queen/kNN/distance-band weights, island report, Moran's I smoke test | libpysal, esda |
| `geo/osm.py` | street network → typed edges, direction and parallel edges preserved | networkx, osmnx |
| `geo/qgis.py` | read-only GeoPackage catalogue, CRS, extent and sample rows over SQLite | none |
| `geo/folium_map.py` | layers, legend, interval buckets, schematic connections, missing-location counts | folium |

Two design decisions are worth stating because they are not obvious from the code.

**Two switches, not one.** `analysis_enabled` answers whether the strategy may compute; `map_visible` answers
whether an authorised reader may see the coordinate layer. Coupling them would hide geodata the project already
holds, which is the opposite of an evidence-first practice.

**A miss is a record.** An unresolved place is a `SpatialNode` with no feature, counted in
`missing_location_report()`. It is not dropped, because a dataset that silently shrinks looks complete.

## Limits a map inherits

### Spatial sampling bias

The corpus is a sample of documents, not of places. A document mentions a place because a source, a beat, a
language and a platform chose to mention it. Coverage therefore follows the sourcing frame: capital cities,
institutions and conflict sites are over-represented; rural areas, minority-language regions and places without
a wire service are under-represented. A dense cluster of mentions is a statement about the collection, and the
methods section must give the frame before it gives the cluster.

*Code consequence:* misses are counted and displayed; the legend shows how many features, nodes and events have
no coordinates.

### Uncertainty

Three uncertainties are recorded rather than averaged away: geocoding precision (a locality centroid is not a
street address), review state (`proposed` until a human decides), and date precision (a year, a month or a
quoted phrase). An alternative candidate is retained when a name is ambiguous.

*Code consequence:* `precision` is required for any located feature; `candidates` survives into the export;
`TemporalExtent.original_text` keeps the phrase a date was read from.

### The modifiable areal unit problem (MAUP)

Any aggregate changes with the areal unit. Municipalities, constituencies, NUTS regions and a hex grid are all
defensible and produce different answers from the same points. The unit is part of the finding, not a rendering
choice. Likewise, a distance measured in degrees has no unit: every metric operation here refuses a geographic
CRS.

*Code consequence:* `require_projected` raises on an unprojected frame; `crs.distance` is explicit in settings;
the round trip checks that an export did not silently reproject.

### The ecological fallacy

A pattern over areas does not license a claim about individuals inside them. "Regions with many data-centre
mentions also have many AI-safety mentions" is a statement about two aggregates, and it cannot support "people
in those regions think X". The same caution runs the other way: a point-level pattern does not aggregate into an
areal claim without a model of the aggregation.

*Code consequence:* the strategy computes no correlation between layers, and the ESDA surface stops at weights,
islands and a single global statistic.

### Co-location is not articulation

This is the error the whole package is shaped to prevent. Two nodes at one coordinate may share a building and
nothing else. An office, a protest and a server hall in the same district are not thereby related, and a line
drawn between them asserts a relation that the corpus does not contain. Carpentier's knot is a claim about how
discursive and material elements *hold together*; proximity is not that claim.

*Code consequence:* no edge is ever created from proximity, co-occurrence or a shared coordinate; every edge
needs a relation type and evidence; an edge without a geometry is `schematic` and is drawn dashed with the label
"schematic connection: no physical route is asserted".

### What is deliberately absent

No hot-spot detection, no cluster interpretation, no spatial regression, no automated event extraction, no
proximity-based linking, no live collection. Weights and a global Moran's I exist so that a later, separately
authorised analysis starts from a tested handle; nothing in this strategy interprets them.

## Review procedure

1. Run `--check` and confirm which optional libraries are present; a missing library disables a capability, not
   the contract.
2. Run `--dry-run` over the place references and read the status counts: `resolved`, `ambiguous`, `unresolved`,
   `abstained`, `refused_restricted`, `provider_error`. A high `abstained` count under `remote_allowed: false` is
   the expected offline result, not a defect.
3. Approve or reject each resolved feature, and choose a candidate for each `ambiguous` one. Until then the
   feature has no geometry.
4. Confirm each proposed role against its cue and surrounding text. A cue table entry is a claim about language
   and can be wrong in metaphor and in reported speech.
5. Fix the areal unit and the metric CRS before any aggregate is reported, and state both in the methods
   section alongside the missing-location counts.

## References

- Nico Carpentier, *The Discursive-Material Knot* (Peter Lang, 2017).
- Manuel DeLanda, *Assemblage Theory* (Edinburgh University Press, 2016).
- Sergio Rey, Dani Arribas-Bel and Levi Wolf, *Geographic Data Science with Python*,
  <https://geographicdata.science/book/>.
- OGC, *GeoSPARQL 1.1*; W3C, *Time Ontology in OWL*.
- Stan Openshaw, *The Modifiable Areal Unit Problem* (CATMOG 38, 1984).
- OSM Nominatim usage policy.

This note and the code it describes are edited collaboratively by Tomi Toivio + LaclauGPT + Language + Internet;
scientific decisions and manuscript authorship remain with the researcher.

LaclauGPT
