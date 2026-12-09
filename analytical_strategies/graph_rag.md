# GraphRAG as an optional Stage 3 strategy

**Status:** first increment, disabled by default. This note documents the storage and adapter choices
introduced for issue #827. It is not a claim that GraphRAG improves analysis.

## What it is

GraphRAG is an **optional read-only retrieval tool** for a Stage 3 strategy. It returns canonical source
identifiers and graph paths; the strategy may render them as clearly labelled enrichment. It never
rewrites Stage 1 or Stage 2, never supplies evidence on its own, and never becomes a required step in the
core pipeline.

The existing `GraphRAGRetriever` in `src/laclaugpt_data_analysis/stage3/rag/query.py` is a deterministic
local term index over an `AnalyticalGraph`. The strategy integration adds two storage choices around it.

## Backends

| `tools.graph_rag_backend` | What it reads | When to use it |
| --- | --- | --- |
| `mongo` (default) | The existing MongoDB GraphRAG index | The normal server-side profile where the corpus and semantic index already live. Requires `storage.backend: mongo` in the current preflight. |
| `sqlite` | One local `AnalyticalGraph` snapshot via `SQLiteGraphStore.read(project_id)` | A laptop, an offline review, or a reproducible hand-off of one project's graph. No server and no credential. |
| `sdk` | A caller-supplied `SDKGraphRAGSession` | A programmatic host that already owns a read-only FalkorDB GraphRAG session. The repository does not import or configure the SDK. |

`sqlite` uses the **existing graph contract**: the snapshot is an `AnalyticalGraph` written by
`SQLiteGraphStore`, not a new database schema. The retrieved context is the existing `RetrievalContext`
with its canonical IDs, scores, graph paths and audit.

## Configuration

A local, disabled example:

```json
{
  "strategy": "example",
  "enabled": false,
  "project_id": "ai26",
  "provider": {"kind": "ollama_local", "model": "gemma4:12b"},
  "storage": {"backend": "sqlite", "sqlite_path": "data/strategies.sqlite3"},
  "tools": {
    "graph_rag": false,
    "graph_rag_backend": "sqlite",
    "graph_rag_sqlite_path": "data/ai26-graph.sqlite3",
    "graph_rag_mode": "graph",
    "graph_rag_top_k": 8
  }
}
```

Turning it on is a deliberate edit: `graph_rag: true`, a project id, and either an existing Mongo profile
or an existing SQLite snapshot. There is **no automatic fallback** from one backend to another.

The SQLite path is resolved relative to the settings file, so a checked-in example can point at
`data/ai26-graph.sqlite3` without embedding an absolute path. A missing file, a project mismatch or a
corrupt snapshot is `unavailable`, not an empty successful result.

## SDK adapter

The adapter is a structural protocol, not an installed dependency:

```python
class SDKGraphRAGSession(Protocol):
    def retrieve(self, query: str, *, top_k: int) -> Any: ...
```

A caller may pass a session to `retrieve(..., sdk_session=session)` or to `run(..., graph_rag_session=session)`. The normaliser accepts a list of
items (or an object with `.items`) and keeps only entries with a `canonical_id` or `source_id`. It copies
the retrieved text as advisory context and ignores any generated answer. A result without attributable
items is not evidence.

The CLI cannot construct an SDK session; with `graph_rag_backend: "sdk"` it reports a preflight problem
rather than pretending the tool worked.

## Evidence boundary

- The graph is a **derived projection**. Its canonical record remains authoritative.
- A retrieved node must resolve to a source identifier before it can appear in a prompt.
- Graph context is advisory. A claim still needs a verbatim evidence span from a Stage 1 stage, checked by
  `validate_evidence`.
- The strategy output is `PROVISIONAL` until a researcher reviews it.
- Project scope is mandatory. A snapshot for one project cannot answer a query for another.

## Tests

`tests/test_issue827_graph_rag_backends.py` covers:

- SQLite snapshot retrieval through `SQLiteGraphStore` and the existing `GraphRAGRetriever`;
- project mismatch failing closed;
- the SDK adapter accepting attributable items and discarding ungrounded prose;
- an SDK backend without a session returning `unavailable`;
- GraphRAG remaining `disabled` by default.

No test sends private corpus material to a cloud provider.

## Explicitly out of scope

- building a graph from new corpus material;
- embedding generation or a vector index;
- a live FalkorDB SDK client, credentials or server configuration;
- ArangoDB read support (its store still exposes write only);
- automatic selection among Mongo, SQLite and SDK;
- activating GraphRAG in any production analysis path.

LaclauGPT
