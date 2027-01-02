# Code and Markdown inventory — Data-Analysis (issue #1064)

Snapshot 2027-01-02 on `origin/main`; measured with `git ls-tree`, line counts and an `ast` pass.
This is the recorded inventory and triage the issue asks for; nothing here renames, deletes or
edits a document. Every `Candidate` row needs Tomi's decision.

## Totals

- Python (excluding `.venv`): **1203 files, 211,464 lines** — `src/` 517, `tests/` 429,
  `scripts/` 16, `tools/` 23; the rest is embedded analysis/multimodality material.
- Markdown (excluding `.venv` / cache): **331 files, 32,537 lines** — `docs/` 147, repository root
  11, the rest prompt assets, package READMEs and skill files.
- This triage table covers the **158 maintained documentation files** (repository root + `docs/`).
  Prompt archives under `src/**/prompts/`, `multimodality/`, `analysis/`, `analytical_strategies/`
  and the agent skill files are assets, not researcher documentation, and are only counted.

## Largest maintained functions in `src/` (`ast`: lines / branches; vendor copies excluded)

| Function | Lines | Branches |
| --- | ---: | ---: |
| `pipelines/ep24/src/experiments/vllm_video_test.py::main` | 316 | 28 |
| `pipelines/ep24/src/roihu_summary.py::analyze_videos` | 302 | 21 |
| `pipelines/ep24/src/ep24_stage_orchestrator.py::run_country` | 296 | 34 |
| `pipelines/ep24/src/roihu_postprocess.py::analyze_responses` | 287 | 20 |
| `pipelines/ep24/src/roihu_preprocess.py::preprocess_dataframe` | 283 | 28 |
| `pipeline.py::analyze_record` | 235 | 7 |
| `pipelines/ep24/src/ep24_sna.py::reconcile_actor_nodes` | 213 | 30 |
| `hungary26_roihu.py::process_record` | 212 | 24 |
| `knowledge_graph/projection.py::project_laclau_record` | 212 | 8 |
| `ep24_roihu/runner.py::process` | 201 | 22 |
| `distributed_worker/handler.py::run_once` | 197 | 32 |
| `periodic_summary/aggregate.py::_aggregate_records` | 194 | 28 |

`pipelines/ep24/src/` has byte-identical vendored copies under `pipelines/ep24/vendor/` for two
files in this table; a split there has to be applied in both or the vendor copy declared generated.

## Reading order

[`README.md`](../README.md) → [`AGENTS.md`](../AGENTS.md) (owner directives and the shared
standards floor) → [`docs/ACTIVE_PIPELINE_WALKTHROUGH.md`](ACTIVE_PIPELINE_WALKTHROUGH.md) (one
synthetic record, stage by stage, with what shapes the interpretation) →
[`docs/REPOSITORY_MAP.md`](REPOSITORY_MAP.md) (where each step lives).

## Documentation triage

Legend: **Keep** = current maintained guide; **Retain (dated/issue record)** = provenance kept
for the record, not a current guide; **Candidate** = a named group to compare for overlap before
revising. All candidate decisions remain with Tomi.

| File | Heading | Lines | Triage |
| --- | --- | ---: | --- |
| `AGENTS.md` | Agent guidance | 473 | Keep (agent directives) |
| `CLAUDE.md` | Claude operation | 78 | Keep (repository policy/guide) |
| `CODEX.md` | Codex operation | 64 | Keep (repository policy/guide) |
| `CODE_OF_CONDUCT.md` | Contributor Covenant Code of Conduct | 128 | Keep (repository policy/guide) |
| `CODING_STYLE.md` | LaclauGPT Data Analysis coding style | 221 | Keep (repository policy/guide) |
| `CONTRIBUTING.md` | Contributor Covenant Code of Conduct | 128 | Keep (repository policy/guide) |
| `DEVELOPING.md` | Developing on this machine | 136 | Keep (repository policy/guide) |
| `EP24_PRIVATE_DATA_REQUIRED.md` | EP24 reprocessing requires the private research layer | 66 | Keep (repository policy/guide) |
| `HERMES.md` | Hermes operation | 78 | Keep (repository policy/guide) |
| `PRIVACY.md` | Privacy and configuration policy | 40 | Keep (repository policy/guide) |
| `README.md` | LaclauGPT Data Analysis | 288 | Keep (entry point) |
| `docs/ACDT_COMPATIBILITY.md` | AC/DT backwards compatibility | 60 | Keep |
| `docs/ACTIVE_PIPELINE_WALKTHROUGH.md` | One record through the active pipeline | 84 | Keep |
| `docs/AI26_AGENT_REVIEW.md` | Human review of AI26 agent output (#602) | 94 | Keep |
| `docs/AI26_ARENA_PRIVACY_BOUNDARY.md` | AI26 arena metadata and the publication privacy boundary (#772) | 91 | Keep |
| `docs/AI26_AUTHOR_DAY_AGGREGATION.md` | AUTHOR/DAY aggregation for short-message services (issue #594) | 216 | Retain (dated/issue record) |
| `docs/AI26_AUTHOR_DAY_PILOT.md` | AI26 AUTHOR/DAY pilot (#594) | 43 | Retain (dated/issue record) |
| `docs/AI26_BOUNDED_RUN_NEXT.md` | Bounded AI26 run-next delegation (#341) | 24 | Retain (dated/issue record) |
| `docs/AI26_CAPACITY_OUTAGE_577.md` | Naming a provider-capacity outage (#577) | 72 | Retain (dated/issue record) |
| `docs/AI26_DISCOURSE_ANALYST_TRENDS.md` | AI26 Discourse Cartographer: deterministic trends (#602) | 78 | Keep |
| `docs/AI26_DISCOURSE_CARTOGRAPHER_DAILY.md` | AI26 Discourse Cartographer: daily report | 54 | Keep |
| `docs/AI26_DISTRIBUTED_WORKER.md` | AI26 distributed analysis worker | 120 | Keep |
| `docs/AI26_FUTURE_TEXT_AND_MEDIA_ENRICHMENT.md` | Future enrichment: linked text, quoted posts, and attached media | 136 | Retain (dated/issue record) |
| `docs/AI26_HERMES_AGENT_CONTRACT.md` | Optional AI26 Hermes agent contract (v1) | 109 | Keep |
| `docs/AI26_ISSUE_341_ACCEPTANCE.md` | #341 — Acceptance record: the AI26 Step 0–9 pipeline | 73 | Retain (dated/issue record) |
| `docs/AI26_ISSUE_382_EP24_DELTA.md` | Issue #382: EP24 late-fix → AI26 Laskin disposition | 31 | Retain (dated/issue record) |
| `docs/AI26_LASKIN_ACCEPTANCE_506.md` | AI26 Laskin deployment and tick acceptance (#506) | 61 | Retain (dated/issue record) |
| `docs/AI26_LASKIN_ANALYSIS.md` | AI26 analysis on Laskin | 483 | Candidate: review as Laskin operations group |
| `docs/AI26_LASKIN_OPERATIONS.md` | AI26 Laskin operations: drift, failure classes and recovery | 235 | Candidate: review as Laskin operations group |
| `docs/AI26_LIVE_INTAKE_POLICY.md` | AI26 live intake and relevance policy (issue #767) | 105 | Keep |
| `docs/AI26_MEDIA_PORT.md` | AI26 local media observations (#586) | 28 | Keep |
| `docs/AI26_MULTIMETHOD_ANALYSIS.md` | AI26 multi-method discourse analysis | 143 | Keep |
| `docs/AI26_MULTIMODAL_METHOD.md` | AI26 multimodal method | 230 | Keep |
| `docs/AI26_NETWORK_PUBLICATION.md` | AI26 graph publication and capacity-aware daily throughput | 145 | Keep |
| `docs/AI26_NOOPUNK_ANALYSIS.md` | AI26 analysis on NooPunk | 305 | Keep |
| `docs/AI26_OPEN_DECISIONS.md` | AI26: the open decisions, with the numbers that make them decidable | 149 | Keep |
| `docs/AI26_PARLIAMENTARY_EVIDENCE.md` | AI26 parliamentary speech evidence (#635) | 38 | Keep |
| `docs/AI26_PHASE1_METHOD.md` | Reading an AI26 record as social-science evidence | 54 | Keep |
| `docs/AI26_PROMPT_BUDGET_425.md` | AI26 prompt budget: the decision (#425) | 98 | Retain (dated/issue record) |
| `docs/AI26_QUALITY_REVIEW_TEMPLATE.md` | AI26 quality-review template for a bounded batch | 64 | Keep |
| `docs/AI26_REFERENCE_CASE.md` | AI26 analysis reference case | 205 | Keep |
| `docs/AI26_REVIEW_QUALITY_AUDIT_444.md` | AI26 review-data quality audit (issue #444) | 112 | Retain (dated/issue record) |
| `docs/AI26_ROIHU_FULL_PIPELINE.md` | AI26 Roihu bounded full-pipeline test alongside Laskin | 130 | Keep |
| `docs/AI26_ROIHU_LASKIN_ANALYSIS.md` | AI26 analysis on CSC Roihu and Laskin | 194 | Keep |
| `docs/AI26_ROIHU_SHARED_RUN.md` | AI26 shared Laskin + Roihu worker (issue #591) | 95 | Keep |
| `docs/AI26_RUNTIME_512_516.md` | AI26 runtime follow-ups (#512–#516) | 29 | Retain (dated/issue record) |
| `docs/AI26_SEEDING_429.md` | #429 — the ready frame is not the analysed frame | 94 | Retain (dated/issue record) |
| `docs/AI26_STEP0_RELEVANCE_GATE.md` | AI26 Step 0: historical batch pilot (#597) | 118 | Candidate: review as Step 0 group |
| `docs/AI26_STEP_BY_STEP.md` | AI26 Step 0–9 mapping and Laskin integration gate | 173 | Keep |
| `docs/AI26_TIKTOK_GWEN_SMOKE_TEST.md` | AI26 TikTok + Gwen Cloud Stage 1 smoke test (#178) | 392 | Retain (dated/issue record) |
| `docs/AI26_TIKTOK_ROIHU_PILOT.md` | AI26 TikTok pilot on CSC Roihu (#650) | 60 | Retain (dated/issue record) |
| `docs/AI26_UPSTREAM_PORT_435.md` | AI26 upstream port: structured output, retries, stale outputs, output audit (#435) | 73 | Retain (dated/issue record) |
| `docs/AI26_UPSTREAM_PORT_586.md` | AI26 #586 incremental port | 52 | Retain (dated/issue record) |
| `docs/AI26_UPSTREAM_PORT_AUDIT.md` | Upstream port audit: Multimodal-Analysis → AI26 Data-Analysis (issue #372) | 262 | Retain (dated/issue record) |
| `docs/AI26_UPSTREAM_SYNC_437.md` | AI26 upstream sync (#437): change matrix against Multimodal-Analysis | 67 | Retain (dated/issue record) |
| `docs/ALLAS_S3_WRITE_VERIFICATION.md` | CSC Allas S3 write verification | 62 | Keep |
| `docs/ANALYSIS_RUNTIME.md` | Analysis runtime architecture | 67 | Keep |
| `docs/ARCHITECTURE.md` | Architecture: where things are | 158 | Keep |
| `docs/BOURDIEU_MCA_GDA.md` | Bourdieu field / social-space layer | 172 | Keep |
| `docs/CANONICAL_RECORD.md` | Canonical analysis record | 122 | Keep |
| `docs/CASTELLS_NETWORK_SOCIETY.md` | Experimental Castells / Network Society analysis | 84 | Keep |
| `docs/CODE_AND_MARKDOWN_INVENTORY.md` | Code and Markdown inventory — Data-Analysis (issue #1064) | 210 | Keep (this inventory) |
| `docs/CODEBOOK_GOVERNANCE.md` | Codebook governance: a country-researcher-owned workflow | 99 | Keep |
| `docs/CODING_STYLE.md` | LaclauGPT Coding Style | 218 | Keep |
| `docs/CORE_ONLY_BOUNDARY_AUDIT.md` | Core-only boundary audit: code, ontology, codebooks, prompts and dependencies (#963) | 229 | Retain (dated/issue record) |
| `docs/CORE_PROMPTS_AND_ONTOLOGY.md` | Core prompts and ontology: the index, and what it cannot promise | 193 | Keep |
| `docs/CORE_STAGES_ONTOLOGY_REVIEW.md` | Core scientific stages: human-readable review specification | 166 | Keep |
| `docs/DATA_ANALYSIS_PIPELINE.md` | Data analysis pipeline | 362 | Keep |
| `docs/DEPLOYMENT_AND_HERMES.md` | Deployment profiles and Hermes operation | 93 | Keep |
| `docs/DISCOURSE_NETWORK_ANALYSIS.md` | Discourse Network Analysis (experimental) | 123 | Keep |
| `docs/DISCOURSE_THEORY_TERMINOLOGY_MAP.md` | Discourse-theory terminology → field map (#370, December 2026) | 158 | Keep |
| `docs/DISTRIBUTED_PROJECT_STORAGE.md` | Distributed project storage | 80 | Keep |
| `docs/EP24_COMPARISON_VALIDATION.md` | Offline EP24 current vs legacy comparison (#399) | 55 | Keep |
| `docs/EP24_ISSUE99_ROIHU.md` | EP24 issue #99: Finland/Poland reprocessing on CSC Roihu | 155 | Retain (dated/issue record) |
| `docs/EP24_LEGACY_PROMPTS.md` | EP24 legacy prompt archive and compatibility contract | 128 | Retain (dated/issue record) |
| `docs/FALKORDB_PROTOTYPE.md` | FalkorDB prototype (read-only, disabled by default) | 78 | Keep |
| `docs/FI_ELECTION_CONTEXT_RAG.md` | Finnish election context RAG (issue #797) | 90 | Keep |
| `docs/FOUR_LAYER_RESEARCH_RECORD.md` | Four-layer research record in Data Analysis | 26 | Keep |
| `docs/HERMES_AI26_LASKIN_HANDOFF.md` | Hermes handoff: AI26 Phase 1 Analysis on Laskin | 137 | Candidate: review as Laskin operations group |
| `docs/HUNGARY26_ROIHU.md` | Hungary26 reprocessing on CSC Roihu | 302 | Keep |
| `docs/INTEROPERABILITY_ANALYSIS.md` | Analysis interoperability: DATS, DNA/rDNA, Python and R | 99 | Keep |
| `docs/ISSUE_19_SOURCE_AUDIT.md` | Issue #19 source audit | 32 | Retain (dated/issue record) |
| `docs/KNOWLEDGE_GRAPH.md` | Analytical knowledge graph contract | 240 | Keep |
| `docs/LEGACY_DISCOURSE_PARITY.md` | Legacy discourse-analysis parity | 62 | Retain (dated/issue record) |
| `docs/LEGACY_HARVEST_382.md` | Legacy harvest audit #382 | 70 | Retain (dated/issue record) |
| `docs/LEGACY_NLP_INTEGRATION.md` | Legacy NLP meets Phase 1 multimodality (#228) | 96 | Retain (dated/issue record) |
| `docs/LEGACY_PHASE1_AUDIT.md` | Phase 1 legacy-code audit and quarantine | 61 | Retain (dated/issue record) |
| `docs/LOCALHOST_WINDOWS.md` | Localhost on Windows: manual debugging profile (#642) | 122 | Keep |
| `docs/LUHMANN_ANALYSIS.md` | Experimental Luhmann / Social Systems analysis layer | 125 | Keep |
| `docs/MERGE_REGISTRY_CONSUMPTION.md` | Consuming the shared label-merge registry (#311) | 74 | Keep |
| `docs/MIGRATION_MAP.md` | Migration map — LaclauGPT-Data-Analysis (issue #2) | 62 | Retain (dated/issue record) |
| `docs/MODALITY_WINDOWS_321.md` | Input windows for PDFs, recordings and images (#321 §2) | 110 | Retain (dated/issue record) |
| `docs/MULTIMODALITY_GUIDE.md` | Multimodality, multimodal social semiotics and multimodal discourse analysis | 188 | Candidate: review as Multimodal group |
| `docs/MULTIMODALITY_PHASE1.md` | Phase 1: Multimodality — how the stages work (#228) | 151 | Candidate: review as Multimodal group |
| `docs/MULTIMODAL_MIGRATION.md` | EP2024 multimodal migration map | 63 | Candidate: review as Multimodal group |
| `docs/MULTI_PIPELINE_ARCHITECTURE.md` | Multi-pipeline architecture (#399) | 79 | Candidate: review as Pipeline architecture group |
| `docs/ONTOLOGY_MAPPING.md` | Ontology mapping: legacy EP24, imported social semiotics, and our custom terms (#228) | 89 | Candidate: review as Ontology group |
| `docs/ONTOLOGY_VIEW.md` | Private source view for the two scientific phases | 31 | Candidate: review as Ontology group |
| `docs/PERIODIC_SUMMARIES.md` | Periodic discourse / ideology summaries | 286 | Keep |
| `docs/PHASE0_LASKIN_CUTOVER.md` | Phase 0 Laskin cutover | 59 | Retain (dated/issue record) |
| `docs/PHASE1_CODEBOOKS_SETTINGS.md` | Phase 1 codebooks and settings | 65 | Keep |
| `docs/PHASE1_OPEN_SOURCE_LIBRARIES.md` | Phase 1 open-source analysis libraries | 33 | Keep |
| `docs/PHASE1_REACTIVATION.md` | Phase 1 reactivation runtime | 61 | Keep |
| `docs/PHASE2_DISCOURSE_THEORY.md` | Phase 2: discourse theory as a pipeline step (#802) | 95 | Keep |
| `docs/PHASE_BRANCHING.md` | Development branches and publication policy | 9 | Retain (dated/issue record) |
| `docs/PIPELINE_CONTEXT_AUDIT.md` | Pipeline context audit | 140 | Retain (dated/issue record) |
| `docs/PLUGIN_PIPELINE.md` | Plugin pipeline architecture | 218 | Candidate: review as Pipeline architecture group |
| `docs/POLITICAL_SCIENCE_ENTITY_RESOLUTION.md` | Political-science entity resolution: what is measured, and what is not (#833) | 74 | Keep |
| `docs/PORT_FROM_MULTIMODAL.md` | Porting applicable fixes from Multimodal-Analysis into AI26 (#372) | 47 | Candidate: review as Multimodal group |
| `docs/PROJECT_REGISTRY.md` | Projects: one pipeline, several studies at once | 112 | Keep |
| `docs/PROMPT_LIBRARY.md` | Prompt library | 90 | Keep |
| `docs/RAG.md` | MongoDB-first graph / vector RAG | 122 | Keep |
| `docs/RDF_INTEROPERABILITY.md` | RDF / Linked Data interoperability | 154 | Keep |
| `docs/README.md` | Documentation index | 176 | Keep |
| `docs/REDIS_COORDINATION.md` | Redis coordination for distributed analysis | 117 | Keep |
| `docs/REDIS_TASK_WORKER.md` | Optional Redis analysis task worker | 67 | Keep |
| `docs/REPOSITORY_GUIDE.md` | Repository navigation for human maintainers | 81 | Candidate: review as Repository guide group |
| `docs/REPOSITORY_MAP.md` | Repository map | 97 | Candidate: review as Repository guide group |
| `docs/RESEARCHER_WALKTHROUGH.md` | One AI26 record through the analysis | 121 | Keep |
| `docs/RESTRICTED_ROIHU_REPROCESSING.md` | Restricted-project reprocessing on CSC Roihu | 170 | Keep |
| `docs/ROIHU_EP24_MODELS.md` | AI26 on CSC Roihu using the EP24 model profile (#642) | 90 | Keep |
| `docs/RUNTIME_DATA.md` | Runtime data layout | 15 | Keep |
| `docs/RUNTIME_PROFILES.md` | Runtime profiles: Laskin (default), CSC Roihu, Localhost (#642) | 66 | Keep |
| `docs/SHARED_CODEBOOK_PHASE1.md` | The shared codebook in Phase 1 (#222) | 57 | Keep |
| `docs/SPATIAL_DISCURSIVE_MATERIAL_ANALYSIS.md` | Spatial discursive-material analysis: method note and limits (#843) | 123 | Keep |
| `docs/STAGE0_AI26_LOCAL.md` | AI26 local Stage 0 screening (#841) | 32 | Candidate: review as Step 0 group |
| `docs/STAGE0_CLI_AND_DISPATCH.md` | Stage 0 extensions: policy file, CLI and dispatch preflight (#841) | 63 | Candidate: review as Step 0 group |
| `docs/STAGE0_SWITCHES_AND_REVIEW.md` | Stage 0 switches, review UI, dispatch guards and classifier comparison (#273) | 80 | Candidate: review as Step 0 group |
| `docs/STAGE1_FOUR_CATEGORIES.md` | Stage 1: one comprehensive description in four categories (#287) | 66 | Keep |
| `docs/STAGE2_DEMAND_ROLES.md` | Demand scope and satisfaction in Phase 2 (#925, #935) | 82 | Keep |
| `docs/STAGE_0_PREPROCESSING.md` | Stage 0: lightweight preprocessing and the relevance gate (issue #273) | 89 | Candidate: review as Step 0 group |
| `docs/STUDY_MEMBERSHIP.md` | Study membership: four states, per study, never inferred (#653) | 56 | Keep |
| `docs/TOPIC_LAYERS_AND_PRODUCTS.md` | Three vocabularies, three products, three instruments (#866) | 101 | Keep |
| `docs/VASAMA_REUSE_AUDIT.md` | VASAMA-OSINT reuse audit for Data Analysis | 58 | Retain (dated/issue record) |
| `docs/VERSIONED_ANALYSIS_PIPELINES.md` | Versioned analysis pipelines (#399) | 37 | Candidate: review as Pipeline architecture group |
| `docs/design/ISSUE_372_UPSTREAM_PORT_INVENTORY.md` | Issue #372 — upstream port inventory (Multimodal → AI26 Data-Analysis) | 236 | Retain (dated/issue record) |
| `docs/ep24-reprocessing.md` | EP24 Finland/Poland Phase 1 reprocessing on CSC Roihu | 116 | Keep |
| `docs/issue-300-remediation.md` | Issue #300: exhausted structured-output budget | 71 | Retain (dated/issue record) |
| `docs/legacy_ep24_prompts/puhti_frame_prompt.md` | Legacy `puhti_frame.py` prompts | 45 | Retain (legacy prompt assets) |
| `docs/legacy_ep24_prompts/puhti_populism_prompt.md` | Legacy `puhti_populism.py` prompt | 111 | Retain (legacy prompt assets) |
| `docs/legacy_ep24_prompts/puhti_postprocess_prompt.md` | Legacy `puhti_postprocess.py` prompt | 22 | Retain (legacy prompt assets) |
| `docs/legacy_ep24_prompts/puhti_summary_prompt.md` | Legacy `puhti_summary.py` prompts | 98 | Retain (legacy prompt assets) |
| `docs/methods/RESEARCH_METHOD_GUIDE.md` | Research method guide — from one record to a reviewed claim | 272 | Keep |
| `docs/methods/critical_ai_studies.md` | Critical AI Studies analysis | 176 | Keep |
| `docs/methods/dna_compatibility.md` | DNA-compatible statement coding | 191 | Keep |
| `docs/methods/phase1_researcher_guide.md` | Researcher guide: from source to reviewed interpretation | 164 | Keep |
| `docs/ontology.md` | Discourse ontology | 31 | Candidate: review as Ontology group |
| `docs/proposals/CANONICAL_DISCOURSE_THEORY.md` | Canonical discourse-theory sources and Stage 2 proposal | 130 | Keep (proposal record) |
| `docs/proposals/EP24_STAGE1_NLP_INTEROPERABILITY.md` | EP24 interoperability: Stage 0–1 (#866) | 27 | Keep (proposal record) |
| `docs/proposals/FI_EU_STAGE1_SOURCES.md` | Finnish and EU political sources in Stage 1 | 75 | Keep (proposal record) |
| `docs/proposals/STAGE0_STAGE1_COMPARATIVE_ENRICHMENT.md` | Stage 0–1 comparative enrichment and projections (#866) | 33 | Keep (proposal record) |
| `docs/proposals/STAGE1_V2_ACTIVATION_853.md` | Stage 1 v2 activation preparation (#853) | 36 | Keep (proposal record) |
| `docs/proposals/STAGE2_DISCOURSE_ANALYSIS_V2.md` | Stage 2 discourse analysis v2: prompt, glossary, memo claims and graph projections | 194 | Keep (proposal record) |
| `docs/proposals/stage1-multimodal/README.md` | Stage 1 multimodal evidence proposal | 150 | Keep (proposal record) |
| `docs/references/FI_EU_POLITICAL_SCIENCE_INDEX.md` | Finnish and EU political-science resource index | 89 | Keep |
| `docs/stage0/EP24_COMPATIBLE_STAGE0_1.md` | EP24-compatible Stage 0–1 contract — proposal for review (#866) | 124 | Candidate: Step 0 group |
| `docs/stage0/EU_PARLIAMENTARY_ARENA.md` | The European Union parliamentary arena (#313) | 74 | Candidate: Step 0 group |
| `docs/study-deployments.md` | Study deployment contracts | 67 | Keep |

