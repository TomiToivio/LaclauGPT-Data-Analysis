# Graph theory: a validated typed graph with deterministic measures

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. The node and
edge vocabulary mirrors the repository's `AnalyticalGraph` contract; the ontology mapping is not
implemented.

## Theory and research questions

A graph is a formal object, not a metaphor. This strategy asks of one record:

1. Which **typed entities** does it contain, and of which kind?
2. Which **typed relations** does the text state between them?
3. What do the **deterministic measures** say: node and edge counts, kind and relation distributions,
   in/out degree, isolated nodes?
4. Is the proposed graph **well formed** — does every edge endpoint exist?

The last question is treated as a hard invariant. A model may propose nodes and relations; it may not
decide whether the graph is valid. A dangling edge raises `GraphIntegrityError`, the record is stored as a
failure, and the batch continues. That is the difference between an interpretation and a defect, and it is
the reason this strategy exists separately from the prose-producing ones.

## References

- The repository graph contract: `laclaugpt_data_analysis/knowledge_graph.py` (`AnalyticalGraph`,
  `Layer`, `KG_SCHEMA_VERSION`) — the schema this projection must not fork.
- The Stage 3 graph notes in [assemblage_graph](../assemblage_theory/assemblage_graph.md) for what a
  graph does and does not claim about a case.
- RDF/ontology interoperability: the projection is emitted as subject–predicate–object triples with a
  documented base URI so a later, reviewed RDF export can consume it without re-reading prose.

No graph-database write happens here. FalkorDB and Mongo projections remain the reviewed exporters'
responsibility.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`. Every
node and edge must carry a verbatim quotation, so a node cannot be conjured from a theme label.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "nodes": [{"node_id": "grid_map", "kind": "document", "label": "grid map", "evidence_ids": ["e1"]}],
  "edges": [{"source": "grid_map", "relation": "constrains", "target": "independence",
             "evidence_ids": ["e1"]}],
  "projection": {
    "base_uri": "https://data.laclaugpt.local/graph/",
    "nodes": 2, "edges": 1,
    "node_kinds": {"document": 1, "concept": 1},
    "relation_types": {"constrains": 1},
    "out_degree": {"grid_map": 1}, "in_degree": {"independence": 1},
    "isolated_nodes": [],
    "triples": [["https://data.laclaugpt.local/graph/grid_map", "laclaugpt:constrains",
                 "https://data.laclaugpt.local/graph/independence"]],
    "computed": "deterministic; validated and derived only from the nodes and edges above",
    "limits": ["no transitive closure", "no inferred edges", "no similarity fill", "endpoints must exist"]
  },
  "summary": "…"
}
```

`projection` is computed by the strategy's `postprocess` hook after evidence validation and replaces
anything the model wrote there.

## Settings and codebook

`settings.example.json` ships disabled. `codebook.json` mirrors the node kinds and relations; changing it
without a reviewed schema decision would fork the graph contract.

## Model, tools, storage

Ollama or Qwen Cloud — a small model is usually enough, because the extraction is short and typed. The
optional graph tool is off by default and, when on, is advisory only: a retrieved passage cannot become a
node unless the record itself is quoted. Storage is MongoDB or SQLite, project-scoped and idempotent.

## Interoperability

The triples use `https://data.laclaugpt.local/graph/` as the base URI and `laclaugpt:` as the predicate
namespace, both configurable in code (`project(base_uri=...)`). No RDF file is written by this strategy;
the triples are a documented, lossless view inside the result row.

## Execution

```bash
python analytical_strategies/graph_theory/graph_theory.py --settings <file> --check
python analytical_strategies/graph_theory/graph_theory.py --settings <file> --dry-run
python analytical_strategies/graph_theory/graph_theory.py --settings <file> --limit 10
```

## Limitations

- **Record-local graphs.** No cross-record resolution; the same actor in two records is two nodes.
- **Closed vocabulary.** Relations outside the seven allowed ones are dropped rather than invented.
- **No graph algorithms beyond degrees.** Paths, communities and centrality are corpus-level operations
  belonging to the reviewed exporters, not to a per-record strategy.
- **Measures are descriptive.** A degree count is not an importance claim.

## Human validation

Check that every node is an entity the text treats as one, and that every relation is stated rather than
assumed. `associated_with` edges should be reviewed before any measure is reported, because they inflate
degree without saying anything.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
