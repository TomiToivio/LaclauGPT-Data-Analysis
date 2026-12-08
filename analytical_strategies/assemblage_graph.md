# Assemblage Graph Theory: representation and limits

Assemblage Graph Theory (AGT) is a proposed computational operationalisation of the Spinoza → Deleuze and Guattari → Hardt and Negri → DeLanda line. The graph is a **formal representation**, not a commitment to network society or systems theory as the primary ontology.

## What the graph preserves

- heterogeneous components: humans, collectives, institutions, documents, devices, infrastructure, signifiers, practices and events;
- material, discursive and expressive roles;
- typed relations with an interpretation and evidence ids;
- provisional, overlapping and nested assemblage memberships;
- temporal validity (`valid_from`, `valid_to`) without inventing a transitive closure;
- the distinction between an observed relation (`empirical`), a coded relation (`coded`) and an interpretive hypothesis (`model-derived`);
- project, source and analysis-run provenance on every node and edge.

## Graph contract decision

The implementation uses the existing `AnalyticalGraph` (`knowledge_graph.py`) and keeps `layer="cross-layer"` with `metadata["assemblage_layer"] = true`. This preserves graph schema `1.0.0` and avoids breaking dashboards or the RDF consumer. The representation is explicit in the graph metadata and in every node’s `properties`:

```json
{
  "representation": "assemblage",
  "assemblage_layer": true,
  "knot_schema": "stage3-knot-v1"
}
```

A later, reviewed schema extension can add a first-class `assemblage` layer and a migration note. It is not required to represent the graph and is not done here.

## Relations

Component relations use the knot vocabulary (`articulates`, `opposes`, `enables`, etc.). Membership uses:

- `member-of`: component → assemblage;
- `nested-in`: assemblage → parent assemblage;
- `overlaps-with`: assemblage ↔ assemblage (undirected).

Membership is marked `provisional` when it came from a `model-derived` knot. No edge is treated as a transitive closure or as evidence of a political frontier.

## What the graph does not claim

- A visible co-occurrence is not an articulation.
- A topic cluster is not an assemblage.
- A graph path is not a causal explanation.
- A network representation is not the assemblage itself.
- Missing links remain missing; the builder does not fill them with similarity guesses.

## Exports

`stage3.export.portable` writes a complete JSON graph, `nodes.csv`, `edges.csv`, and `graph_manifest.json` with a digest and counts. These are local, reproducible derived outputs. MongoDB and FalkorDB remain optional, disabled adapters: this local implementation writes JSON/CSV and refuses `mongo`/`falkordb` unless a reviewed adapter is added. The FalkorDB helper requires an explicit caller-supplied client and never opens a connection itself.
