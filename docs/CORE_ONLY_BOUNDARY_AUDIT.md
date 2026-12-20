# Core-only boundary audit: code, ontology, codebooks, prompts and dependencies (#963)

*Status: public audit record, 2026-12-19. It covers the code in this repository and the synthetic
tests that guard it. Real project data, private codebooks and live deployments are out of scope;
they are covered by the private repository and the operational docs.*

## 1. The boundary being audited

The 2026-12-15 core-freeze directive (tracked in #380) locks the default analysis to Phase 0–2 and
makes every other theory or method an **optional Phase 3 extension**: explicitly selected, opt-in,
disabled by default, and never able to block the core. In the terms the repository uses:

| Layer | In the default core | Out of the default core |
|---|---|---|
| Phase 0 | technical preprocessing, ingestion, handoff | — |
| Phase 1 | Kress & van Leeuwen multimodality: evidence proposal, frame, summary | — |
| Phase 2 | Laclau/Mouffe discourse analysis (articulation, antagonism, signifiers) | — |
| — | structural infrastructure (storage, LLM transport, graph export) | — |
| Phase 3 | — | every other theory or method: Critical AI Studies, DNA statement coding, SNA, Luhmann, assemblage, controversy mapping, Palonen formula of populism, Jasanoff sociotechnical imaginaries, ManifestoBERTa, graph theory, graph RAG, political science entity resolution, cyborg anthropology, spatial discursive-material analysis |

The authorities for the boundary are [PHASE_BRANCHING.md](PHASE_BRANCHING.md),
[LEGACY_HARVEST_382.md](LEGACY_HARVEST_382.md), `analysis/DECEMBER_CORE.md`
and [CORE_STAGES_ONTOLOGY_REVIEW.md](CORE_STAGES_ONTOLOGY_REVIEW.md).

## 2. How this audit was done

1. Read the authorities above and the core-freeze record (#380, #949, #950, #953, #954, #969).
2. Enumerated every optional surface **from the tree**, not from memory: the `analytical_strategies/`
   directories, the extension registry in `stages/registry.json`, the prompt families, the codebook
   files under `codebooks/public/` and the optional-dependency groups in `pyproject.toml`.
3. Measured what the default core actually loads: imported `laclaugpt_data_analysis.canonical_pipeline`
   in a clean interpreter and inspected `sys.modules` (numbers in §3.4).
4. Re-ran the acceptance tests and cited them by id, so every claim below has a failing-test trap.

## 3. Code

### 3.1 The default pipeline

`src/laclaugpt_data_analysis/stages/registry.json` lists nine canonical stage entries, in reading order:

| id | phase label | module |
|---|---|---|
| `handoff` | collection_handoff | — (conditional; a record arrives from Data Collection) |
| `preprocess` | phase_1 | `preprocess` |
| `frame` | phase_1_optional_media | `frame` |
| `video` | phase_1_optional_media | `video` |
| `summary` | phase_1 | `summary` |
| `laclau` | phase_1 | `laclau` |
| `postprocess` | phase_1 | `postprocess` |
| `evidence` | phase_1_integrity | `evidence` |
| `graph` | phase_1_export | `graph` |

### 3.2 Optional extensions that live beside the core

`registry.json` also has a `phase_2_stages` list with two optional entries:

| id | phase_status | module | note |
|---|---|---|---|
| `dna` | `experimental_phase_2` | `laclaugpt_data_analysis.dna_statement_coding` | Disabled by default; provisional output for human review; must never block Phase 1 |
| `sna` | `experimental_phase_2` | `laclaugpt_data_analysis.sna` | Theory-neutral network helpers, under their conventional names; non-blocking |

**Label note.** `experimental_phase_2` predates the 2026-12-15 freeze wording "Phase 3". It is the
same position — optional, off by default, non-blocking — but the literal value is read by registry
consumers, so it was not renamed in this audit. Recorded here as a mapping, not hidden.

Module-level optional theory layers (not strategy directories):

- `critical_ai.py` — Critical AI Studies (prompts `critical_ai.system`, `critical_ai.analysis`).
- `dna_statement_coding.py` — DNA statement coding (prompts `dna.statement_coding_system`,
  `dna.statement_coding`); registry id `dna`.
- `analysis/luhmann.py` — Luhmann / social systems; its doc states *"optional, experimental,
  disabled by default"* ([LUHMANN_ANALYSIS.md](LUHMANN_ANALYSIS.md)); codebook
  `codebooks/public/luhmann_social_systems_v1.yaml`.
- `sna/` — Social Network Analysis; registry id `sna`.
- `stage3/` — the standalone CLI package (`stage3/__main__.py`), carrying assemblage, knot, graph
  RAG, discourse graphs, signifier dossier and political-science adapters. Run separately, not
  imported by the canonical run.
- `rag.py` — graph/vector RAG. Infrastructure-backed and optional (needs MongoDB/embeddings).

### 3.3 The optional strategy surface

`analytical_strategies/` holds **13 optional strategies** plus one reference pattern:

| directory | what it is (from its README title) |
|---|---|
| `assemblage_theory` | Assemblage Theory: components, relations and capacities of a discursive-material knot |
| `controversy_mapping` | Controversy mapping: the statement layer of a dispute |
| `critical_ai_studies` | Critical AI Studies: evidence-linked critical coding of AI discourse |
| `cyborg_anthropology` | Cyborg anthropology: posthumanist and cybernetic readings, kept distinct |
| `discourse_graphs` | Discourse Graphs module |
| `discourse_network_analysis` | Discourse Network Analysis: attributed statements and deterministic measures |
| `formula_of_populism` | Formula of Populism (Palonen) — optional Phase 3 analytical strategy |
| `graph_rag` | Graph RAG (optional) |
| `graph_theory` | Graph theory: a validated typed graph with deterministic measures |
| `manifestoberta` | ManifestoBERTa-style policy coding — optional Phase 3 analytical strategy |
| `political_science` | Political science: entity resolution and political classification |
| `sociotechnical_imaginaries` | Sociotechnical Imaginaries (Jasanoff) — optional Phase 3 analytical strategy |
| `spatial_discursive_material_analysis` | Spatial Discursive-Material Analysis |
| `analytical_strategy_example` | the reference strategy every optional strategy follows (pattern, not a method) |

`analytical_strategies/` is discovered by directory, so `registry.json` is not an exhaustive list of
this surface. This table is the human inventory; `tests/test_963_core_only_boundary_audit.py`
fails when the directory listing gains a strategy the table does not name.

### 3.4 Isolation mechanics and runtime evidence

- **Default-off gate.** `stages/optional.py` runs an extension only when the project config selects
  it (`enabled(ctx, "<name>", default=False)`). Nothing runs unless selected; at most one of
  `critical_ai` / `dna_statement_coding` can run in a single pass.
- **Failure cannot escape.** Every extension call goes through `attempt()`, which catches and
  records `analysis.plugin_failures[<name>]` — `error` is the exception *class*, `required: false`,
  and the message is not stored (it could carry the analysed source span). The record is
  serialisable, so a run that lost an extension is distinguishable from one that never asked.
- **Core-only run makes exactly the two core LLM calls** (multimodal summary + discourse), with no
  extension prompt issued and `plugin_failures == {}`
  (`tests/test_issue949_core_only_isolation.py::test_core_only_run_makes_exactly_the_two_core_calls`).
- **Selection is explicit** — selecting one extension runs only that one
  (`…::test_selecting_one_extension_runs_only_that_extension`), and a failing extension cannot block
  the core (`…::test_a_failing_extension_cannot_block_the_core`), cannot lose legacy fields
  (`…::test_a_failing_extension_does_not_lose_legacy_fields`), and leaves the core output identical
  (`…::test_the_core_is_identical_with_and_without_a_failing_extension`). Commits `e85dc5d` (#953),
  `88a00ef` (#954).
- **Runtime import boundary** — a clean child interpreter runs a full AI26 core and loads **no**
  module under `analytical_strategies` or `laclaugpt_data_analysis.strategies`; a positive control
  proves the detector fires when the surface is loaded; the core never calls the shared strategy
  entry point (`tests/test_issue359_core_runtime_isolation.py`; commit `4825734`, #969). The generic
  profile runs the same cleanly.
- **Measured import (2026-12-19, repo `.venv`):** importing
  `laclaugpt_data_analysis.canonical_pipeline` loads 284 new modules; the only third-party top-level
  packages are `pydantic` (with its support packages) and `yaml`; zero optional modules.

## 4. Ontology

`ontology/laclaugpt.ttl` (38 lines) defines only the Laclau/Mouffe core vocabulary:

- 15 `rdfs:Class` terms: `Document`, `Actor`, `Concept`, `Signifier` (`EmptySignifier`,
  `FloatingSignifier`, `NodalPoint` as subclasses), `Articulation`, `Equivalence`, `Difference`,
  `Antagonism`, `Frontier`, `Affect`, `AnalysisAssertion`, `AnalysisRun` (⊑ `prov:Activity`).
- 17 `rdf:Property` terms: `sourceDocument`, `subject`, `object`, `relation`, `articulates`,
  `equivalentTo`, `differentFrom`, `antagonisticTo`, `constructsFrontier`, `expressesAffect`,
  `surfaceForm`, `confidence`, `analysisMethod`, `model`, `modelVersion`, `promptVersion`,
  `validated`.

`ontology/context.jsonld` (15 lines) is the JSON-LD context for the same namespace. No optional
theory term (assemblage, Luhmann system, CDA category, sociotechnical imaginary, policy code) is
defined in the core ontology; optional outputs are namespaced as plugin results under
`analysis.plugin_results` and mapped separately. Changes to the locked core ontologies stay behind
the #293 owner approval gate ([CORE_PROMPTS_AND_ONTOLOGY.md](CORE_PROMPTS_AND_ONTOLOGY.md)).

## 5. Codebooks

Core / methodology codebooks in `codebooks/public/`:

| file | role |
|---|---|
| `phase1_v1.yaml` | public Phase 1 methodological vocabulary for the evidence-to-discourse contract (`phase1-public-v1`) |
| `multimodal_semiotics_v1.yaml` | project-agnostic Phase 1 multimodal social-semiotics vocabulary (Kress & van Leeuwen layer) |
| `ai26_v2.yaml` | AI26 study codebook (public paper layer; project-level, not a theory extension) |
| `ep24_fi_pl_v2.yaml` | EP24 Finland/Poland public methodology and language grounding |
| `hungary26_context_v1.yaml` | Hungary26 public election context (recognition/chronology only) |
| `ai26_relevance_candidate_v2.yaml` | relevance candidate list, `enabled: false` until reviewed — not ideology coding |
| `luhmann_social_systems_v1.yaml` | **optional** — Luhmann layer codebook; `1.0.0-experimental`, used only by the disabled-by-default Luhmann layer |

`ai_spiralism.md` and `seed_ai_formations.md` are conceptual seed notes, not codebooks. Project
codebooks are study data, not a core theory gate; the core method codebook is the Phase 1 pair
above. Private codebooks never live here.

## 6. Prompts

The prompt index is [CORE_PROMPTS_AND_ONTOLOGY.md](CORE_PROMPTS_AND_ONTOLOGY.md) (generated from the
tree on 2026-12-15): **55 prompt files**, of which **13 are referenced by a canonical stage module**,
17 elsewhere in `src`, and 25 have no literal reference in `src`. It is guarded by
`tests/test_issue359_prompt_inventory_doc.py`.

- **Core prompt ids** (via `stages/prompt_map.py`): `multimodal.system`,
  `multimodal.frame_analysis`, `multimodal.summary_analysis`, `multimodal.video_analysis`,
  `laclau.system`, `laclau.discourse_analysis`.
- **Optional families** (referenced outside `stages/` or by an optional strategy):
  `critical_ai.*`, `dna.*`, `luhmann.extraction`, `studies.*`, `ai26.relevance`, `stage0.*`,
  `parliamentary.evidence`, `periodic_summary.narrative` and the legacy `ep24` profile ids kept for
  the EP24 round trip.
- No prompt text was edited by this audit; the locked prompts are referenced unchanged.

## 7. Dependencies

`pyproject.toml` separates the base install from optional groups:

- **Base (always installed):** `pydantic`, `PyYAML`, `feedparser`, `requests`.
- **Optional extras:** `vision`, `analysis`, `arrow`, `nlp`, `topics`, `phase1-nlp`, `ollama`, `rag`,
  `falkordb`, `rdf`, `geo`, `geo-analysis`, `remote`, `dev`, `all`.

The core import measurement (§3.4) confirms that the default import path pulls only `pydantic` and
`yaml` from third-party code; every other library is reached lazily from an optional module or an
extra. A base-only install can therefore import and run the canonical pipeline; tests that call an
optional backend skip when the extra is missing.

## 8. Acceptance evidence (#963)

| acceptance criterion | evidence |
|---|---|
| audit code, ontology, codebooks, prompts and dependencies | this document, §3–§7 |
| core-only synthetic processing with no optional calls | `tests/test_issue949_core_only_isolation.py::test_core_only_run_makes_exactly_the_two_core_calls`; `tests/test_issue359_core_runtime_isolation.py` |
| explicit synthetic legacy profile round trip | `tests/test_issue359_ep24_roundtrip.py` (16 tests), `tests/test_issue359_ep24_pipeline_roundtrip.py`, `tests/test_issue359_ep24_envelope_through_core.py` |
| explicit plugin selection and isolated failure | `tests/test_issue949_core_only_isolation.py` (selection / failure / identity tests); `tests/test_issue949_optional_plugins.py` |
| no loss of existing fields | `test_a_failing_extension_does_not_lose_legacy_fields`; `test_unknown_fields_and_nulls_survive`; `test_types_and_nulls_survive_the_run` |
| public documentation and tests | this file + `tests/test_963_core_only_boundary_audit.py` (inventory guard); links in [docs/README.md](README.md) |
| preserve scientific locks | no prompt text, ontology term or codebook edited; the #293 owner gate is untouched |

## 9. Findings and remaining gaps

1. **Registry is not the complete inventory.** Only `dna` and `sna` appear in `phase_2_stages`,
   while 13 strategies are discovered by directory. This document's table plus the guard test is
   the complete inventory; a registry entry per strategy was not added (out of scope, would need
   the loader contract to change).
2. **Phase label drift.** `experimental_phase_2` is the literal label for the two optional registry
   stages while the directive calls that layer Phase 3. Left as-is and documented (§3.2).
3. **Real-corpus validation is private.** This audit is generic and synthetic only; running it on
   EP24/AI26 data is a private-repository task.
4. **Live deployments are not audited here.** A deployed project config can enable extras by
   configuration; that is by design and outside this document's scope.

## 10. Re-running the audit

```bash
cd LaclauGPT-Data-Analysis
.venv/bin/python -m pytest tests/test_963_core_only_boundary_audit.py \
  tests/test_issue949_core_only_isolation.py tests/test_issue949_optional_plugins.py \
  tests/test_issue359_core_runtime_isolation.py tests/test_issue359_prompt_inventory_doc.py -q
```
