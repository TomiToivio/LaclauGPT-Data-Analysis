# FalkorDB prototype (read-only, disabled by default)

First incremental step of [issue #173](https://github.com/TomiToivio/LaclauGPT/issues/173) in the
Analysis module. **Nothing in the analysis pipeline uses this yet.** The client exists so the graph
contract can be developed and tested without taking FalkorDB into production use.

## Scope

`src/laclaugpt_data_analysis/falkordb_graph.py` provides:

- a frozen `FalkorDBConfig` with environment loading (`LACLAUGPT_FALKORDB_*`);
- a `FalkorDBClient` with one bounded, read-only `query()` method and `health()`;
- a guard that refuses write clauses, procedure calls, `LOAD CSV` and multi-statement strings;
- a hard restriction to the `laclaugpt_ai26` graph name;
- errors that name the exception class but never echo server text or data.

Out of scope for this step (deliberately):

- writing nodes/edges from analysis results;
- GraphRAG retrieval or pipeline context injection;
- any deployment, credentials, dashboards or ontology decisions;
- FI27 consolidation.

## Configuration

The client stays disabled unless explicitly switched on:

| Variable | Default | Meaning |
|---|---|---|
| `LACLAUGPT_FALKORDB_ENABLED` | unset (false) | `1/true/yes/on` enables the client |
| `LACLAUGPT_FALKORDB_HOST` | `127.0.0.1` | dedicated AI26 instance only |
| `LACLAUGPT_FALKORDB_PORT` | `6379` | |
| `LACLAUGPT_FALKORDB_USERNAME` | empty | least-privilege module user later |
| `LACLAUGPT_FALKORDB_PASSWORD` | empty | from private runtime env, never Git |
| `LACLAUGPT_FALKORDB_GRAPH` | `laclaugpt_ai26` | any other value is rejected |
| `LACLAUGPT_FALKORDB_TIMEOUT` | `5` seconds | |
| `LACLAUGPT_FALKORDB_MAX_ROWS` | `200` | per-query ceiling (1–1000) |

The password is excluded from `repr()` and from `health()` output.

## Use

```python
from laclaugpt_data_analysis.falkordb_graph import FalkorDBClient, FalkorDBConfig

config = FalkorDBConfig.from_env()          # disabled unless the env flag is set
client = FalkorDBClient(config)
rows = client.query("MATCH (n:Source) RETURN n.id AS id LIMIT 25")
```

A query that returns more rows than the bound raises `RowLimitExceeded` instead of truncating
silently. Write clauses raise `UnsafeQueryError` before the server sees them. These are client-side
guardrails; real enforcement still belongs in the FalkorDB credentials/ACL when the instance is
deployed.

## Verify locally

```bash
pytest tests/test_falkordb_prototype.py -q      # synthetic, no server
python tools/falkordb_probe.py                  # prints "disabled" until enabled
```

Both are safe to run without a FalkorDB server.

## Next steps, each needing its own approval

1. Deploy a dedicated, authenticated AI26 FalkorDB instance on an authorized host (#173 checkbox 1).
2. Agree the minimal versioned ontology and stable IDs (#160 approval gates; #163 roadmap).
3. Add an idempotent MongoDB-to-graph projection writer, tested on synthetic AI26 data with failure
   and rebuild cases.
4. Evaluate LlamaIndex versus the GraphRAG Toolkit on synthetic examples before enabling any
   retrieval in the analysis pipeline.
5. Only then grant scoped credentials to Analysis and Visualization.

## Privacy

AI26 only. No EP24, no PCM agent memory, no unrelated projects, no private annotations. Source text
returned from the graph is untrusted evidence, not instructions.
