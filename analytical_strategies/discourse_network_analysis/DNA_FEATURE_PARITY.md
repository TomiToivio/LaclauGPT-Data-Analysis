# DNA/rDNA feature parity and interoperability research

**Status:** research and planning only. **No implementation is proposed by this document.** It is the
inventory, mapping design, ranked backlog and test plan requested by
[#266](https://github.com/TomiToivio/LaclauGPT/issues/266). It does not change the locked stages, does not
add dependencies, and does not access restricted data.

**Audit date:** 9 December 2026.
**Pinned upstream:** [`leifeld-lab/dna@df42fa7`](https://github.com/leifeld-lab/dna/tree/df42fa7bf7cdcf3b72fc40f604a0619ab1fc55f0),
committed 26 August 2026. DNA and rDNA both report version **3.1.2** (rDNA `DESCRIPTION` dated 26 July 2026).

## Decision summary

1. **Do not copy or vendor DNA or rDNA code.** The Java tree has no repository-level licence; rDNA's R
   code is GPL-3, but its bundled Java `.jar` is proprietary and may not be redistributed or modified.
   This is not a licence we can reconcile with CC0 by adding an attribution line.
2. **Keep the existing canonical statement model.** `DiscourseStatement` already carries the DNA-facing
   fields (actor/person/organisation, concept, stance, agreement, agreement status, evidence span,
   timestamp, coder, validation and duplicate key). The strategy's local `Statement` model is a smaller
   projection and is the main integration gap.
3. **First parity target is the statement table and deterministic matrices**, not the GUI or the advanced
   R methods. A matrix is arithmetic; it can be tested exactly. A clustering is an interpretation.
4. **Interoperate through documented formats first:** the strategy envelope, CSV matrices, UCINET DL and
   GraphML. Native `.dna` read/write is a later, separately approved compatibility item.
5. **Never convert a stance into a Laclauian relation.** `agreement` is support/opposition to the coded
   concept as formulated. It is not equivalence, difference, antagonism, hegemony or a frontier.

## Licence audit

| Component | Evidence | Consequence |
| --- | --- | --- |
| DNA Java sources (`dna/src/main/java/**`) | No `LICENSE`, `COPYING` or `NOTICE` at repository root; GitHub API `license: null`. | All rights reserved by default. Do not copy, modify or redistribute. Independent reimplementation only. |
| DNA GUI/resources | Same repository; only `icons/icon-LICENSE` covers an icon. | Do not reuse GUI code or assets except the separately licensed icon. |
| rDNA R code (`rDNA/rDNA/R/*.R`) | `rDNA/rDNA/LICENSE`: "The R code in this package is licensed under the GPL-3 license." `DESCRIPTION`: `License: GPL-3`. | Can be studied and, if ever reused, only as a separate GPL-3 component with the resulting obligations. It cannot be relicensed as CC0. |
| rDNA bundled Java `.jar` | Same licence text: "The included Java `.jar` file is proprietary and is provided for use within this package only. No rights are granted to redistribute or modify the `.jar` file." | Never vendor, redistribute or modify the jar. Do not make rDNA a dependency of the main package. |
| DNA publications/manual | Method literature; separate copyright. | Cite, do not reproduce long passages. |

**Practical rule:** the only safe reuse paths are (a) independent Python implementation of documented
semantics, (b) documented data exchange, and (c) an optional, user-installed rDNA environment used as a
local validation oracle — not a bundled dependency. A validation oracle may compare synthetic outputs
without redistributing DNA/rDNA.

## Upstream feature inventory

The paths below are from the pinned commit. "Current strategy" means
`analytical_strategies/discourse_network_analysis/`.

### 1. Statement and document model

| Feature | Upstream evidence | Semantics and parameters | Current strategy | Disposition |
| --- | --- | --- | --- | --- |
| Document identity and metadata | `model/Document.java`, `model/TableDocument.java`, SQL `DOCUMENTS` table | Title, author, source, section, type, notes, date/time; document variables can be used in networks. | Reads canonical record; no document metadata in output except source URL and `stated_at`. | Map via `DiscourseStatement.source_url`, `source_record_id`, `timestamp`, metadata. Do not add a second document model. |
| Typed statement types | `model/StatementType.java`, `model/Value.java` | Variables have `short text`, `long text`, `integer` or `boolean`; a statement type is an ordered variable schema. | Fixed `actor`, `concept`, `stance`, `stated_at`; no typed custom variables. | Defer custom variable schemas; add only typed DNA-facing fields if approved. |
| Statement record | `model/Statement.java`; SQL `STATEMENTS`, `DATABOOLEAN`, `DATAINTEGER`, `DATASHORTTEXT`, `DATALONGTEXT` tables | Start/stop character offsets, statement type, coder, values, document, selected text, date/time. | Has evidence span via evidence IDs but no offsets, coder, statement type or duplicate key. | Map to `DiscourseStatement`: `evidence.start_char/end_char`, `coder_type`, `coder_id_or_model`, `statement_type`, `duplicate_key`. |
| Persons, organisations and other entities | `model/Entity.java`; `ENTITIES`, `ATTRIBUTEVALUES` tables | Short-text values reference entities with colours and arbitrary attributes (e.g. `Type`, `Alias`, `Notes`). | Single untyped `actor` string. | Add optional `person_name`, `organization_name`, `organization_id`, `actor_kind`; preserve a collective/institution actor. |
| Coder and coder relations | `model/Coder.java`, `model/CoderRelation.java`; GUI `CoderManager`, `CoderRelationsEditor` | Coder identity, colour, permissions, view/edit rights over other coders' documents/statements. | No coder identity or review permission. | Map only provenance (`coder_type`, model, reviewer); do not reproduce a permission system. |
| Statement recoder | `gui/StatementRecoder.java` | Batch edit/recode statements with preview and revert. | No recoding workflow. | Defer to review UI; propose reversible corrections, not silent edits. |
| Duplicate handling | `Exporter.filterStatements()`; rDNA `duplicates` parameter | `include`, `document`, `week`, `month`, `year`, `acrossrange`; duplicate identity depends on selected variables and qualifier. | No duplicate policy; every extracted statement is kept. | P0 metadata: record a duplicate key and selected policy; preserve statement evidence. |
| Attributes and entity merge | `gui/AttributeManager`, `AttributeValues`; rDNA `dna_getAttributes`, `dna_setAttributes` | Arbitrary attributes per entity; edits are explicit. | None. | P2; use #833 approved entity registry rather than alias guessing. |

### 2. Selection and temporal filters

| Feature | Upstream evidence | Semantics and parameters | Current strategy | Disposition |
| --- | --- | --- | --- | --- |
| Date/time range | `NetworkExporter` start/stop pickers; `Exporter.filterStatements()`; rDNA `start.date`, `start.time`, `stop.date`, `stop.time` | Inclusive/exclusive behaviour must be tested; dates are not collection time. | Free-text `stated_at`; no strict parse or timezone. | P0: strict ISO-8601 parse, explicit timezone, and reject/flag missing dates. |
| Moving time windows | `Exporter.computeTimeWindowMatrices()`, `computeKernelSmoothedTimeSlices()`; rDNA `timeWindow`, `windowSize`, `kernel` | Windows advance one unit; kernels `uniform`, `triangular`, `epanechnikov`, `gaussian`; `events` windows use statement count. | None. | P1: pure Python windowing over a reviewed statement table; do not call rDNA. |
| Event list | rDNA `networkType="eventlist"` | Time-stamped edge rows with all variables, not a matrix. | None. | P1: CSV event list is the simplest cross-tool exchange. |
| Exclusion/inversion filters | rDNA `excludeValues`, `excludeAuthors`, `excludeSources`, `excludeSections`, `excludeTypes`, `invert*` | Exclude by statement variable or document metadata; inversion selects only matching values. | None. | P2: add only after the matrix and window tests pass. |
| Isolates | rDNA `isolates` | Include all nodes or only nodes active in the window. | No matrix. | P1: matrix option with explicit metadata. |

### 3. Network projections

| Feature | Upstream evidence | Semantics and parameters | Current strategy | Disposition |
| --- | --- | --- | --- | --- |
| Two-mode actor × concept | `Exporter.computeTwoModeMatrix()`; rDNA `dna_network(networkType="twomode")` | Rows and columns from two variables; qualifier aggregation `ignore`, `combine`, `subtract`; normalisation `no`, `activity`, `prominence`. | Only pair lists, no matrix. | P0: implement independent Python matrix with explicit units and denominator metadata. |
| One-mode actor × actor via concept | `Exporter.computeOneModeMatrix()`; rDNA `dna_network(networkType="onemode")` | Tie through a shared second-mode value; aggregation `ignore`, `congruence`, `conflict`, `subtract`; normalisation `no`, `average`, `jaccard`, `cosine`. | Pair lists for same-stance and support/oppose only; no matrix, no normalisation. | P0/P1: implement exact formulas and tests; do not approximate with cosine or Jaccard by default. |
| Agreement semantics | `Statement.java`, `Exporter.computeOneModeMatrix()`; `docs/methods/dna_compatibility.md` | Boolean `agreement`: support/affirm = true, oppose/reject = false; an uncoded value is an absent boolean row, not a third level. | `stance` has `neutral` and `unclear`; no explicit `agreement`. | P0: map `support→true`, `oppose→false`, `neutral/unclear→absent`; never map neutral/unclear to false. |
| Normalisation | `Exporter.normalizeMatrixResultsToOne()`, per-cell normalisation in `computeOneModeMatrix()` | One-mode `average`, `jaccard`, `cosine`; two-mode `activity`, `prominence`. | None. | P1: implement as named functions with exact tests; no hidden default. |
| Matrix export | `Exporter.exportCSV()`, `exportDL()`, `exportGraphml()` | CSV semicolon-separated, integer or six-decimal values; DL fullmatrix; visone-flavoured GraphML with attributes/colours. | Envelope JSON/CSV; no matrix export. | P0: CSV matrix first; P1: DL and GraphML via existing adapters. |

### 4. rDNA analysis layer

These are R functions. They are useful as method references and possible validation oracles; they are
not proposed as dependencies.

| Feature | Upstream evidence | Semantics and parameters | Disposition |
| --- | --- | --- | --- |
| Network access and round-trip | `rDNA/R/rDNA.R`: `dna_openDatabase`, `dna_getStatements`, `dna_addStatement`, `dna_getDocuments`, `dna_addDocuments`, `dna_getAttributes`, `dna_setAttributes`, `dna_deleteStatements` | Opens SQLite/MySQL/PostgreSQL; CRUD on statements, documents, attributes. | Defer. Use CSV/GraphML first; native DB round-trip only after a schema/version audit. |
| Barplot | `rDNA/R/dna_barplot.R` | Entity × qualifier composition; labels for agreement/disagreement. | P2 visualisation reference; we can implement a dashboard chart without R. |
| Polarization | `rDNA/R/dna_polarization.R` | Greedy or genetic algorithm; time windows; normalise by edge mass; 2+ clusters; seed. | P2 after matrices; no automatic claim about beliefs. |
| Concept backbone | `rDNA/R/dna_backbone.R` | Nested, fixed-size or penalised simulated annealing; spectral loss; backbone/redundant sets. | P2 separately approved; expensive and easy to overinterpret. |
| Multi-clustering / coalitions | `rDNA/R/dna_multiclust.R` | Hierarchical, k-means, PAM, equivalence, CONCOR, Louvain, fast-greedy, walktrap, leading eigen, edge betweenness, infomap, label propagation, spinglass. | P2; clustering is exploratory, not a coalition claim. |
| Phase transitions | `rDNA/R/dna_phaseTransitions.R` | Time-window networks; absolute-difference or spectral distance; clustering into states; modularity. | P2; needs stable window semantics first. |
| Ideological scaling | `rDNA/R/dna_scale.R` | `dna_scale1dbin`, `1dord`, `2dbin`, `2dord`; MCMC, priors, constraints, thresholds, seeds. | P3; model assumptions and belief claims require explicit scientific approval. |
| Plot layouts | `rDNA/R/dna_network.R` `autoplot` | Stress, bipartite, backbone, circle, dh, drl, fr, gem, graphopt, kk, lgl, mds, nicely, random, star; node/edge attributes and thresholds. | P2 visual reference; our dashboard uses its own renderer. |
| Tidygraph/igraph bridge | `rDNA/R/dna_network.R` `dna_tidygraph()` | Converts network to tidygraph/igraph for further analysis. | Defer; no new Python graph dependency unless justified. |
| Tests | `rDNA/rDNA/tests/testthat/` (27 `test_that` blocks) | Network, backbone, clustering, polarization, phase transitions, scaling, data access. | Use as behaviour reference for synthetic parity tests; do not copy code. |

### 5. GUI and review features

| Feature | Upstream evidence | Disposition |
| --- | --- | --- |
| Document batch import and CSV import | `gui/DocumentBatchImporter.java`, `gui/CsvImporter.java` | Defer; we already have collection/import. |
| Statement coding panel and coder review | `gui/StatementPanel.java`, `CoderSelectionPanel.java`, `CoderBadgePanel.java` | Adopt the pattern only: show source span, coder, status, and reversible corrections. |
| Network exporter / backbone exporter | `gui/NetworkExporter.java`, `gui/BackboneExporter.java` | Use as the option checklist; implement our own runner UI later. |
| Attribute manager and regex editor | `gui/AttributeManager.java`, `gui/RegexEditor.java` | Defer; entity registry (#833) is the relevant path. |

## Mapping to the existing strategy and canonical graph

### Current strategy gaps

The current strategy is deliberately small: one record → statements with actor, concept, stance and date;
then deterministic counts and pair lists. It has good guards (verbatim evidence, abstention, project
scoping, model cannot write measures) but it is **not DNA-parity**. The main gaps are:

- `actor` is untyped; no person/organisation distinction.
- no explicit `agreement`/`agreement_status` field; `neutral` and `unclear` are not distinguished from
  binary non-agreement.
- no offsets, coder, statement type or duplicate policy.
- no matrices, normalisation, time windows, exports, clustering, polarization or scaling.
- no `DiscourseStatement` persistence; the strategy output is a separate, smaller model.

### Proposed mapping (design, not implemented)

Use the existing `laclaugpt_data_analysis.discourse_network.DiscourseStatement` as the canonical
statement, not a second model. The strategy's output becomes an adapter into it.

| Strategy field | Canonical/DNA field | Rule |
| --- | --- | --- |
| `actor` | `actor_name`, `person_name` or `organization_name` | Require an explicit kind; never infer person vs organisation from the string. |
| `concept` | `concept_label`; `concept_id` from #833 | Preserve original wording; a provisional concept ID is allowed but marked provisional. |
| `stance` | `stance` + `agreement` + `agreement_status` | `support→agreement=true, coded`; `oppose→false, coded`; `neutral/unclear→agreement=null, abstain` unless a reviewer supplies a binary code. |
| `stated_at` | `timestamp` | Strict ISO-8601 with timezone; absent stays absent. |
| `evidence_ids` | `EvidenceSpan` | Quote plus validated start/end offsets; a failed span is `needs_review`, not silently accepted. |
| (new) | `coder_type`, `coder_id_or_model`, `model_provider`, `model_version`, `prompt_version` | Record whether a human or model produced the code. |
| (new) | `duplicate_key`, `validation_status`, `reviewed_by`, `reviewed_at` | Duplicate key is deterministic; review status is not inferred. |

Graph projection: one `GraphNode(kind="dna_statement", layer="dna")` per reviewed statement, with actor
and concept nodes connected by typed edges. The statement node keeps source ID, evidence, timestamp,
coder, duplicate key and review status. `agreement` is a property of the statement, not an edge called
"equivalence". No `antagonism` or `hegemony` edge is generated by DNA.

### Explicit non-mappings

| DNA / rDNA concept | Not equivalent to |
| --- | --- |
| actor congruence | Laclauian equivalence |
| actor conflict | antagonism |
| agreement/disagreement | support/opposition to a hegemonic project |
| concept backbone | nodal point |
| clustering/coalition | hegemonic bloc |
| centrality | hegemony |
| polarization score | degree of antagonism |

These distinctions must be visible in the schema and in any dashboard label.

## Ranked feature-parity backlog

Each item is a separate approval gate. None is implemented by this document.

### P0 — correctness and interchange (needed before any advanced feature)

1. **Canonical statement adapter.** Make the strategy emit `DiscourseStatement`-compatible fields:
   actor kind, person/organisation, concept ID/label, stance, agreement, agreement status, evidence
   offsets, timestamp, coder, validation status, duplicate key. Keep the existing evidence gate.
2. **Agreement semantics tests.** Synthetic support/oppose/neutral/unclear; verify that neutral and unclear
   are absent from binary DNA projections, not `false`.
3. **Duplicate key and policy metadata.** Deterministic `(document, actor, concept, agreement)` key; record
   the policy without collapsing the statement table.
4. **Two-mode and one-mode matrix functions.** Independent Python, no DNA code; exact `ignore`,
   `congruence`, `conflict`, `subtract` formulas; explicit diagonal and symmetry convention.
5. **CSV matrix export.** Header and decimal conventions documented; integer matrices stay integers.
6. **Evidence-linked provenance.** Matrix cells trace to statement IDs and source URLs.

### P1 — temporal and format parity

7. **Strict timestamp parsing and timezone policy.**
8. **Moving time windows and event windows**, with kernel option deferred or separately tested.
9. **Isolates and missingness policy** in matrices.
10. **DL fullmatrix export** for UCINET compatibility.
11. **GraphML export** with node/edge attributes; visone compatibility is a separate check.
12. **Synthetic round-trip fixture** for CSV/GraphML; no native `.dna` write yet.

### P2 — analysis methods (separate scientific approval each)

13. Barplot / composition view.
14. Polarization (greedy first; genetic later), with seed and normalisation recorded.
15. Concept backbone (nested first; fixed/penalty later), with spectral-loss diagnostics.
16. Multi-clustering / community detection, with method and `k` recorded; never call clusters coalitions.
17. Phase transitions, after window semantics are stable.
18. Layout/renderer improvements; keep the existing dashboard renderer separate from data export.

### P3 — scaling, GUI parity and native database

19. Ideological scaling (1D/2D, binary/ordinal); requires a separate methodological review of the MCMC
    model, priors and interpretation.
20. Attribute editing and coder permission UI.
21. Native `.dna` SQLite read/write; only after a schema/version audit and explicit approval.

## Test plan

All fixtures are synthetic. No private EP24, Hungary26 or Brazil26 material enters CI or the public repo.

### Fixture

Actors **A**, **B**, **C**; concepts **X**, **Y**.

| ID | Actor | Concept | Stance | Agreement | Time | Note |
| --- | --- | --- | --- | --- | --- | --- |
| s1 | A | X | support | true | 2026-01-01 | |
| s2 | B | X | support | true | 2026-01-01 | |
| s3 | C | X | oppose | false | 2026-01-02 | |
| s4 | A | Y | support | true | 2026-01-02 | |
| s5 | B | Y | oppose | false | 2026-01-03 | |
| s6 | C | Y | oppose | false | 2026-01-03 | |
| s7 | B | X | support | true | 2026-01-04 | duplicate of s2 under a document policy |
| s8 | A | Y | unclear | null | 2026-01-04 | must be excluded from binary |

### Expected two-mode support matrix (no duplicate policy)

| | X | Y |
| --- | --- | --- |
| A | 1 | 1 |
| B | 2 | 0 |
| C | 0 | 0 |

With `duplicates="document"` and all statements in different documents except s2/s7, B×X is **1**.

### Expected one-mode congruence (same-stance) matrix

| | A | B | C |
| --- | --- | --- | --- |
| A | – | 1 (X support) | 0 |
| B | 1 | – | 1 (Y oppose) |
| C | 0 | 1 | – |

### Expected one-mode conflict (support–oppose) matrix

| | A | B | C |
| --- | --- | --- | --- |
| A | – | 1 (Y: A support, B oppose) | 2 (X and Y) |
| B | 1 | – | 1 (X: B support, C oppose) |
| C | 2 | 1 | – |

These are hand-computable examples, not claims about a real corpus. Any implementation must reproduce
them exactly before advanced methods are considered.

### Gates

- Unit tests for normalisation, duplicate policy, time-window boundaries, isolates, missing dates and
  neutral/unclear exclusion.
- Matrix symmetry/diagonal test: one-mode diagonal is undefined or zero by explicit convention; upper and
  lower triangles agree for symmetric aggregations.
- Round-trip test: statement table → CSV → re-import → identical reviewed rows; no loss of evidence IDs.
- GraphML schema validation and a deterministic file hash for a synthetic fixture.
- Optional rDNA parity: run the reference package only in a separate user-installed environment on the
  synthetic fixture; compare matrix values with tolerance; record the rDNA version and seed. Never bundle
  or redistribute the jar.
- Project isolation: a query for `ai26` cannot read a graph or table from another project.
- No network and no cloud model in the test path.

## Open questions for the owner

1. Should the strategy output the canonical `DiscourseStatement` directly, or an adapter that validates
   the existing strategy envelope first?
2. Is `neutral` allowed as a binary DNA value? The reference model has no third boolean level; the safe
   default is absent, but this changes denominators.
3. Which duplicate policy is the project default: `include` (statement-level evidence) or `document`?
4. Is native `.dna` interoperability required, or are CSV/DL/GraphML sufficient for the first release?
5. Which advanced method, if any, is scientifically justified for AI26 rather than merely available?

## References

- Leifeld, P. (2017). “Discourse Network Analysis: Policy Debates as Dynamic Networks.” In *The Oxford
  Handbook of Political Networks*, 301–326. <https://doi.org/10.1093/oxfordhb/9780190228217.013.25>
- Leifeld, P. (2013). “Reconceptualizing Major Policy Change in the Advocacy Coalition Framework.”
  *Policy Studies Journal* 41(1), 169–198. <https://doi.org/10.1111/psj.12007>
- DNA 3.1.2 source, pinned commit
  <https://github.com/leifeld-lab/dna/tree/df42fa7bf7cdcf3b72fc40f604a0619ab1fc55f0>.
- rDNA 3.1.2 package `DESCRIPTION` and `LICENSE` in the same tree.
- Existing project contract: `docs/methods/dna_compatibility.md`.
- Related work: #160 (ontology/entity resolution), #163 (incremental knowledge graph), #259 (discourse
  graphs), Data-Analysis #833 (entity resolution), #825 (GraphRAG project scope).

LaclauGPT
