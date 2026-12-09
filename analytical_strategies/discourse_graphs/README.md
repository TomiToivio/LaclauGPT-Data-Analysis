# Discourse Graphs — module

Optional Stage 3 strategy ([#259](https://github.com/TomiToivio/LaclauGPT/issues/259),
[#825](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/825)). **Disabled by default.**
Core pipeline unaffected.

| file | purpose |
|---|---|
| `codebook.json` | layers, node kinds, relation kinds, and the mappings that are refused |
| `discourse_graph_v1.schema.json` | versioned JSON Schema, generated from the Pydantic model so it cannot drift |
| `settings.example.json` | strategy and plugin settings, both off |
| `../../src/.../discourse_graphs/` | implementation: `schema.py`, `build.py`, `export_obsidian.py`, `import_diff.py` |

## The scope defect this issue found, and the fix

`GraphRAGRetriever` recorded its `filters` in the audit and then searched the **whole graph** —
`LocalGraphIndex.search(query, top_k=top_k)`, no filters. A caller filtering `project_id="ai26"` could receive
EP24 nodes *while its own audit recorded a scope restriction that had never been applied*. A wrong answer
that documents itself as scoped is worse than an obvious failure, because the audit is what a reviewer checks.

Fixed in `stage3/rag/scope.py` with two structural rules:

1. **No scope, no results.** A retriever without an authorised project returns nothing and reports `unscoped`.
2. **Mismatched scope, no results.** Caller project ≠ graph project → `scope_mismatch`, no items. Never
   "closest match", never the union.

Remaining filters apply per node and **fail closed**: a node that does not record the filtered field is
excluded, because unknown is not matching. An unrecognised filter key excludes everything rather than
silently widening the query.

The pipeline now passes `authorized_project_id=config.project_id`. `tests/test_issue825_rag_scope.py` pins the
matrix: ok / case-insensitive ok / mismatch / filter-only scope / no scope / filter contradicting the graph.

## Graph RAG is a separate plugin

Not a component of this strategy. Different concern (retrieval vs representation); retrieval is cross-layer;
optionality should be per capability; failure independence. Composition rule: Graph RAG may read a Discourse
Graph as one retrievable layer and must cite the layer and node it came from.

## Vault edits are a diff, never an apply

`import_diff.diff_vault()` compares a vault to the graph it came from and returns `ProposedChange` objects.
There is no write path: no `apply`, no commit, no graph mutation, and `VaultDiff.applied` is always `False`.
A researcher's note is a reading offered for review, not a parsed assertion.

## Storage

`settings.example.json` offers `json | csv | mongodb | sqlite`, with Mongo as the intended default once a
study is live. The exchange file is the contract; the store is an implementation detail behind it.

## Not implemented, not claimed

- No round-trip semantics verified in the real Discourse Graphs plugin — that needs a human to open a vault.
- No LLM extraction of graph nodes. Projection is deterministic from explicit fields only; extraction requires
  separate approval and, for media, the consent rule that a sitting MP's video is not sent for ASR.
- No FalkorDB projection of these nodes.

LaclauGPT
