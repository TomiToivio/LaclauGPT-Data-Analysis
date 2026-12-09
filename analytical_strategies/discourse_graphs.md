# Discourse Graphs — analytical strategy

Optional Stage 3 strategy for [#259](https://github.com/TomiToivio/LaclauGPT/issues/259). **Disabled by
default.** Nothing in Stage 1 or Stage 2 depends on it, and it adds no dependency to the core pipeline.

Implementation: `src/laclaugpt_data_analysis/stage3/discourse_graphs/`
Tests: `tests/test_issue259_discourse_graphs.py`

## What it is

A **projection**, not an ontology adoption. Our records are rendered into the Discourse Graphs vocabulary —
questions, claims, evidence, relations — so that a researcher can inspect a synthesis in an Obsidian vault with
the real plugin. It does not claim the two vocabularies agree, and the places where they do not are encoded in
the types.

## Three layers, kept apart

| layer | contains | may not contain |
|---|---|---|
| **empirical** | actors, source documents, attributed utterances, evidence spans, signifiers | a research finding |
| **interpretation** | candidate Laclauian readings, role assignments, frontiers, model output | a validated conclusion |
| **synthesis** | researcher questions, claims about the corpus, scholarly evidence, counterevidence | a speaker's assertion presented as a finding |

Enforced structurally: every node kind is bound to one layer in `NODE_KIND_LAYER`, and a node that declares the
wrong layer fails validation. `ResearchQuestion` in the empirical layer is a validation error, not a style
problem.

## Crosswalk, with its constraints

| Discourse Graphs | LaclauGPT | Constraint |
|---|---|---|
| Question | research question | a political demand is not a question; questions come only from an explicit `questions` field |
| Claim | attributed utterance **or** research claim | reviewed + `claim_kind: research_claim` → synthesis; everything else stays an attribute utterance |
| Evidence | existing evidence span | evidence IDs are mandatory; a node without evidence is reported, never created |
| supports / opposes | **evidential** support / counterargument | produced only from `evidential_support` / `counterevidence` |
| custom node / edge | actor, signifier, articulation, role, assemblage | contextual roles, not intrinsic types; existing IDs reused |

## The non-equivalences

These are the mappings this module refuses, and it says so out loud rather than leaving it to reviewer
diligence:

| never mapped | why |
|---|---|
| `equivalence` → `supports` | evidential support says *this material bears on that claim*; equivalence is a constitutive relation between identities whose contents persist. One arrow makes a Laclauian finding look like a citation |
| `antagonism` → `opposes` | an antagonist blocks the constitution of an identity; it is not a piece of counterevidence |
| `articulation` → any edge | articulation modifies the identity of what it links; as a link it would read as association |
| hashtag / topic → arena or ideology | a discovery label is not a classification |

A refused mapping is written into `unmapped` with its reason, so the export silently losing a relation is
impossible — the loss is part of the output.

## Configuration

```yaml
project_id: ai26
enabled: true
discourse_graphs:
  enabled: true
  export: obsidian        # none | json | obsidian
  vault_path: /home/tomi/vaults/ai26-dg   # local directory only
  require_reviewed_claims: true
```

**EP24 is refused.** An EP24 project cannot export a vault or an exchange file: a vault is as shareable as a
CSV, and the existing gate covered only `graph.export` and `rag.enabled` until this strategy extended it.

## Graph RAG: a separate strategy, not part of this one

**Decision: keep Graph RAG separate.** It composes with this strategy; it is not a component of it.

| reason | detail |
|---|---|
| different concern | this strategy is a *representation and exchange* format; Graph RAG is a *retrieval method*. Coupling them makes each depend on the other's configuration |
| retrieval is cross-layer | the issue asks to evaluate read-only retrieval "across the layers" — empirical, interpretation and synthesis. Binding retrieval to one projection limits it to what that projection exports |
| optionality is per-capability | a researcher who wants a vault should not get an index; a researcher who wants retrieval should not have to adopt the Discourse Graphs vocabulary |
| failure independence | an index build failing must not block an export, and an export schema change must not invalidate an index |
| it already exists | `stage3/rag/` is an independent, attributable retriever; the strategy layer is not the right place to hide it |

**The composition rule, stated so it cannot be assumed away:** Graph RAG may *read* a Discourse Graph as one
retrievable layer, alongside the assemblage graph and the empirical records. That is a documented edge between
two optional plugins, not a merge. Retrieval results must cite the layer and node they came from, and never
rewrite a baseline analysis.

## What is implemented

- conservative projection from explicit analysis fields;
- Obsidian vault export (one file per node, wikilinks, `index.md` with unmapped relations and limitations);
- EP24 refusal; disabled by default; deterministic output;
- 10 tests covering layer discipline, the refusal of `equivalence` → `supports`, evidence-only node creation,
  EP24 isolation and deterministic export.

## What is not implemented, and is not claimed

- **No round-trip import.** Reading researcher edits back from a vault needs round-trip semantics verified in
  the real plugin, which has not been done. The issue requires that verification before an import exists.
- **No FalkorDB projection** of these nodes, and **no Graph RAG index** over them.
- **No verification in the actual Discourse Graphs plugin.** The vault is written to the documented
  Markdown/frontmatter conventions; whether the plugin renders nodes and relations correctly is exactly the
  check the pilot exists to perform, and it needs a human to open the vault.
- **No real AI26 material.** The pilot question — how Finnish parliamentary actors articulate global AI
  controversies — is exercised on synthetic records only until the owner approves material.

LaclauGPT
