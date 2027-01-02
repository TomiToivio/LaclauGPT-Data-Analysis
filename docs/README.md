> **Publication status:** Phase labels in this document are historical; the former phase roadmap is retired. Current research is not phase-gated. See the umbrella [publication policy](https://github.com/TomiToivio/LaclauGPT/blob/main/AGENTS.md).

# Documentation index
Every document in `docs/`, grouped by what it is for. This includes the
`methods/`, `design/` and `legacy_ep24_prompts/` subdirectories; each entry is the file's own
title, so it cannot drift from what the file says about itself. Start with
[ARCHITECTURE.md](ARCHITECTURE.md) if you are new to the repository.
- [Research method: source evidence to human review](AI26_PHASE1_METHOD.md)
- [One AI26 record through the analysis](RESEARCHER_WALKTHROUGH.md) — the five active stages, the file and function for each, and what a researcher can check afterwards
- [Phase 1 multimodality: how the stages work (#228)](MULTIMODALITY_PHASE1.md) — ontology, codebook, four stage prompts, validated record, Mongo and FalkorDB mappings, and the live run that rejected two model replies
- [Finnish election context RAG (#797)](FI_ELECTION_CONTEXT_RAG.md) — the reviewed public seed, the read-only retrieval and the opt-in Step 4 context; nothing activates automatically
- [Stage 1 multimodal evidence proposal (#783)](proposals/stage1-multimodal/README.md) — review draft accompanying the standalone schema and validator
- [Shared codebook in Phase 1 (#222)](SHARED_CODEBOOK_PHASE1.md)
- [AI26 agent output review (#602)](AI26_AGENT_REVIEW.md)
- [Projects: one pipeline, several studies (#140)](PROJECT_REGISTRY.md) — project profiles, the fail-closed registry rules and how a new study is added
- [Study membership: four states per study (#653)](STUDY_MEMBERSHIP.md) — yes / no / uncertain / not_assessed, review that supersedes without erasing, and why missing is never negative
- [Runtime profiles: Laskin, Roihu, Localhost (#642)](RUNTIME_PROFILES.md) — the profile/model matrix, selection order, and why a video job is refused outside Roihu
## AI26 operations and runtime
- [AI26 AUTHOR/DAY pilot (#594)](AI26_AUTHOR_DAY_PILOT.md)
- [AUTHOR/DAY aggregation for short-message services (#594)](AI26_AUTHOR_DAY_AGGREGATION.md)
- [AI26 arena metadata and the publication privacy boundary (#772)](AI26_ARENA_PRIVACY_BOUNDARY.md)
- [Future enrichment: linked text, quoted posts and attached media (design only)](AI26_FUTURE_TEXT_AND_MEDIA_ENRICHMENT.md)
- [AI26 Step 0: the local relevance gate (#597)](AI26_STEP0_RELEVANCE_GATE.md)
- [AI26 Step 0 relevance gate (#597)](AI26_STEP0_RELEVANCE.md)
- [AI26 Discourse Cartographer: deterministic trends (#602)](AI26_DISCOURSE_ANALYST_TRENDS.md)
- [AI26 Discourse Cartographer: daily report (#602)](AI26_DISCOURSE_CARTOGRAPHER_DAILY.md)
- [Bounded AI26 run-next delegation (#341)](AI26_BOUNDED_RUN_NEXT.md)
- [AI26 distributed analysis worker](AI26_DISTRIBUTED_WORKER.md)
- [AI26 live intake and relevance policy (issue #767)](AI26_LIVE_INTAKE_POLICY.md)
- [AI26 TikTok + Gwen Cloud Stage 1 smoke test (#178)](AI26_TIKTOK_GWEN_SMOKE_TEST.md)
- [AI26 TikTok pilot on CSC Roihu (#650)](AI26_TIKTOK_ROIHU_PILOT.md)
- [AI26 shared Laskin + Roihu worker](AI26_ROIHU_SHARED_RUN.md)
- [#341 — Acceptance record: the AI26 Step 0–9 pipeline](AI26_ISSUE_341_ACCEPTANCE.md)
- [Issue #382: EP24 late-fix → AI26 Laskin disposition](AI26_ISSUE_382_EP24_DELTA.md)
- [EP24-compatible Stage 0–1 contract (proposal, review-only)](stage0/EP24_COMPATIBLE_STAGE0_1.md)
- [The European Union parliamentary arena (#313)](stage0/EU_PARLIAMENTARY_ARENA.md)
- [AI26 Laskin deployment and tick acceptance (#506)](AI26_LASKIN_ACCEPTANCE_506.md)
- [AI26 analysis on Laskin](AI26_LASKIN_ANALYSIS.md)
- [AI26 Laskin operations: drift, failure classes and recovery](AI26_LASKIN_OPERATIONS.md)
- [AI26 multi-method discourse analysis](AI26_MULTIMETHOD_ANALYSIS.md)
- [AI26 multimodal method](AI26_MULTIMODAL_METHOD.md)
- [Input windows for PDFs, recordings and images (#321 §2)](MODALITY_WINDOWS_321.md) — the windowing half of the token/media/image limits; the allocation half stays in `prompt_budget` (#425)
- [Multimodality, multimodal social semiotics and multimodal discourse analysis](MULTIMODALITY_GUIDE.md) — the Stage 1 working vocabulary, the order of analysis, and the rules that keep it scientific (agent version: `skills/multimodal-social-semiotics/SKILL.md`)
- [Phase 1: multimodality — how the stages work](MULTIMODALITY_PHASE1.md)
- [AI26 graph publication and capacity-aware daily throughput](AI26_NETWORK_PUBLICATION.md)
- [AI26 analysis on NooPunk](AI26_NOOPUNK_ANALYSIS.md)
- [AI26: the open decisions, with the numbers that make them decidable](AI26_OPEN_DECISIONS.md)
- [AI26 prompt budget: the decision (#425)](AI26_PROMPT_BUDGET_425.md)
- [AI26 quality-review template for a bounded batch](AI26_QUALITY_REVIEW_TEMPLATE.md)
- [AI26 analysis reference case](AI26_REFERENCE_CASE.md)
- [AI26 review-data quality audit (issue #444)](AI26_REVIEW_QUALITY_AUDIT_444.md)
- [AI26 Roihu bounded full-pipeline test alongside Laskin](AI26_ROIHU_FULL_PIPELINE.md)
- [AI26 Roihu EP24 model profile and batch submission](ROIHU_EP24_MODELS.md)
- [AI26 analysis on CSC Roihu and Laskin](AI26_ROIHU_LASKIN_ANALYSIS.md)
- [AI26 runtime follow-ups (#512–#516)](AI26_RUNTIME_512_516.md)
- [#429 — the ready frame is not the analysed frame](AI26_SEEDING_429.md)
- [AI26 Step 0–9 mapping and Laskin integration gate](AI26_STEP_BY_STEP.md)
- [AI26 upstream port: structured output, retries, stale outputs, output audit (#435)](AI26_UPSTREAM_PORT_435.md)
- [Upstream port audit: Multimodal-Analysis → AI26 Data-Analysis (issue #372)](AI26_UPSTREAM_PORT_AUDIT.md)
- [AI26 incremental media port](AI26_UPSTREAM_PORT_586.md)
- [AI26 local media observations and upstream audit](AI26_MEDIA_PORT.md)
- [AI26 upstream sync (#437): change matrix against Multimodal-Analysis](AI26_UPSTREAM_SYNC_437.md)
- [Hermes handoff: AI26 Analysis on Laskin](HERMES_AI26_LASKIN_HANDOFF.md)
## Pipelines and analysis stages
- [Analysis runtime architecture](ANALYSIS_RUNTIME.md)
- [Stage 0: lightweight preprocessing and the relevance gate (#273)](STAGE_0_PREPROCESSING.md)
- [Demand scope and satisfaction in Phase 2 (#925, #935)](STAGE2_DEMAND_ROLES.md) — democratic vs popular as an evidenced scope, satisfaction as its own question, and abstention as a verdict with a reason
- [AI26 local Stage 0 screening (#841)](STAGE0_AI26_LOCAL.md) — opt-in profile: Lingua language identification with an English/Finnish gate, spaCy NER and approved alias normalization, local Gemma signifier screening; uncertain cases hold rather than reject
- [Legacy NLP meets Phase 1 multimodality (#228)](LEGACY_NLP_INTEGRATION.md) — topics become signifier candidates (never roles), spaCy categories get one treatment each (persons matched and anonymised, places geocoded, events dated), and sentiment becomes targeted or is not reported
- [Three vocabularies, three products (#866)](TOPIC_LAYERS_AND_PRODUCTS.md) — ManifestoBERTa codes, LLM topics and signifiers kept apart; manifest/translate/NewsSentiment instruments that abstain; graph, timeline and map as deterministic projections of one extraction
- [Stage 0–1 comparative enrichment and projections (#866)](proposals/STAGE0_STAGE1_COMPARATIVE_ENRICHMENT.md) — ManifestoTopic, LLM topic and signifier kept distinct; metadata captured separately; deterministic projections, no new numbered steps
- [EP24 Stage 1 NLP interoperability proposal (#866)](proposals/EP24_STAGE1_NLP_INTEROPERABILITY.md) — the review-only schema and crosswalk for typed entities, event links and targeted sentiment
- [Stage 0 extensions: deterministic enrichment, the six policy modes, hold-not-reject, the record contract and why the shipped configuration is shadow mode](STAGE0_CLI_AND_DISPATCH.md)
- [Stage 1 v2: approved prompts, activation gate and sealed handoff (#853)](proposals/STAGE1_V2_ACTIVATION_853.md)
- [Bourdieu field / social-space layer](BOURDIEU_MCA_GDA.md)
- [Experimental Castells / Network Society analysis](CASTELLS_NETWORK_SOCIETY.md)
- [Data analysis pipeline](DATA_ANALYSIS_PIPELINE.md)
- [One record through the active pipeline](ACTIVE_PIPELINE_WALKTHROUGH.md)
- [Discourse Network Analysis (experimental)](DISCOURSE_NETWORK_ANALYSIS.md)
- [Analytical knowledge graph contract](KNOWLEDGE_GRAPH.md)
- [FalkorDB read-only prototype (#173)](FALKORDB_PROTOTYPE.md)
- [Spatial discursive-material analysis: method note and limits (#843)](SPATIAL_DISCURSIVE_MATERIAL_ANALYSIS.md) — optional geography infrastructure, disabled by default: geocoding that abstains, GeoSPARQL/OWL-Time, PySAL smoke tests, a read-only GeoPackage view, the Folium coordinate layer, and the limits a map inherits (sampling bias, MAUP, ecological fallacy, co-location ≠ articulation)
- [AI26 daily task throughput (#577)](AI26_CAPACITY_OUTAGE_577.md)
- [Consuming the shared label-merge registry (#311)](MERGE_REGISTRY_CONSUMPTION.md)
- [Experimental Luhmann / Social Systems analysis layer](LUHMANN_ANALYSIS.md)
- [Multi-pipeline architecture (#399)](MULTI_PIPELINE_ARCHITECTURE.md)
- [Periodic discourse / ideology summaries](PERIODIC_SUMMARIES.md)
- [Pipeline context audit](PIPELINE_CONTEXT_AUDIT.md)
- [Plugin pipeline architecture](PLUGIN_PIPELINE.md)
- [Prompt library](PROMPT_LIBRARY.md)
- [Core-only boundary audit: code, ontology, codebooks, prompts and dependencies (#963)](CORE_ONLY_BOUNDARY_AUDIT.md) — what the default Laclau/Mouffe core contains, where each optional Phase 3 extension lives, and the evidence that none of them can block a core run
- [Optional AI26 Hermes agent contract (v1)](AI26_HERMES_AGENT_CONTRACT.md)
- [MongoDB-first graph / vector RAG](RAG.md)
- [FI election context: sources, seeding and the opt-in Step 4 adapter](FI_ELECTION_CONTEXT_RAG.md)
- [Redis coordination for distributed analysis](REDIS_COORDINATION.md)
- [Optional Redis analysis task worker](REDIS_TASK_WORKER.md)
- [Versioned analysis pipelines (#399)](VERSIONED_ANALYSIS_PIPELINES.md)
## Research record and data contracts
- [CSC Allas S3 write verification](ALLAS_S3_WRITE_VERIFICATION.md)
- [Canonical analysis record](CANONICAL_RECORD.md)
- [AI26 parliamentary evidence (#635)](AI26_PARLIAMENTARY_EVIDENCE.md) — what a plenary speech record must carry, and how its Finnish spans and translation are kept apart
- [Distributed project storage](DISTRIBUTED_PROJECT_STORAGE.md)
- [Four-layer research record in Data Analysis](FOUR_LAYER_RESEARCH_RECORD.md)
- [Analysis interoperability: DATS, DNA/rDNA, Python and R](INTEROPERABILITY_ANALYSIS.md)
- [Migration map — LaclauGPT-Data-Analysis (issue #2)](MIGRATION_MAP.md)
- [RDF / Linked Data interoperability](RDF_INTEROPERABILITY.md)
- [Runtime data layout](RUNTIME_DATA.md)
- [Discourse ontology](ontology.md)
## Deployment and hosting
- [AC/DT backwards compatibility](ACDT_COMPATIBILITY.md)
- [Deployment profiles and Hermes operation](DEPLOYMENT_AND_HERMES.md)
- [Localhost on Windows: manual debugging profile (#642)](LOCALHOST_WINDOWS.md) — exact Ollama Cloud models, model directory and opt-in profile
- [Phase 0 Laskin cutover](PHASE0_LASKIN_CUTOVER.md)
- [Study deployment contracts](study-deployments.md)
## EP24, Hungary26 and legacy studies
- [Offline EP24 current vs legacy comparison (#399)](EP24_COMPARISON_VALIDATION.md)
- [EP24 issue #99: Finland/Poland reprocessing on CSC Roihu](EP24_ISSUE99_ROIHU.md)
- [EP24 legacy prompt archive and compatibility contract](EP24_LEGACY_PROMPTS.md)
- [Hungary26 reprocessing on CSC Roihu](HUNGARY26_ROIHU.md)
- [Issue #19 source audit](ISSUE_19_SOURCE_AUDIT.md)
- [Legacy discourse-analysis parity](LEGACY_DISCOURSE_PARITY.md)
- [Legacy harvest audit (#382)](LEGACY_HARVEST_382.md)
- [Phase 1 legacy-code audit and quarantine](LEGACY_PHASE1_AUDIT.md)
- [EP2024 multimodal migration map](MULTIMODAL_MIGRATION.md)
- [Phase 1 codebooks and settings](PHASE1_CODEBOOKS_SETTINGS.md)
- [Phase 2: discourse theory as a pipeline step](PHASE2_DISCOURSE_THEORY.md)
- [Stage 0 and Stage 1 comparative enrichment proposal](proposals/STAGE0_STAGE1_COMPARATIVE_ENRICHMENT.md)
- [Codebook governance: a country-researcher-owned workflow (#721)](CODEBOOK_GOVERNANCE.md)
- [Political-science entity resolution: what is measured (#833)](POLITICAL_SCIENCE_ENTITY_RESOLUTION.md)
- [Stage 1: one comprehensive description in four categories (#287)](STAGE1_FOUR_CATEGORIES.md)
- [Stage 0 extensions: policy file, CLI and dispatch preflight](STAGE0_CLI_AND_DISPATCH.md)
- [Stage 0 switches, review UI and classifier comparison](STAGE0_SWITCHES_AND_REVIEW.md)
- [Finnish election context RAG](FI_ELECTION_CONTEXT_RAG.md)
- [The shared codebook in Phase 1](SHARED_CODEBOOK_PHASE1.md)
- [Phase 1 open-source analysis libraries](PHASE1_OPEN_SOURCE_LIBRARIES.md)
- [Phase 1 reactivation runtime](PHASE1_REACTIVATION.md)
- [Development branches and retired publication roadmap](PHASE_BRANCHING.md)
- [Porting applicable fixes from Multimodal-Analysis into AI26 (#372)](PORT_FROM_MULTIMODAL.md)
- [Restricted-project reprocessing on CSC Roihu](RESTRICTED_ROIHU_REPROCESSING.md)
- [VASAMA-OSINT reuse audit for Data Analysis](VASAMA_REUSE_AUDIT.md)
- [EP24 Finland/Poland Phase 1 reprocessing on CSC Roihu](ep24-reprocessing.md)
- [Issue #300: exhausted structured-output budget](issue-300-remediation.md)
## Research methods

- [Core scientific stages: human-readable review specification (#929, #925)](CORE_STAGES_ONTOLOGY_REVIEW.md) — the draft Stage 1 and Stage 2 specification awaiting Tomi's lock; describes the proposal, not active behaviour
- [Private source view for the two scientific phases (#929)](ONTOLOGY_VIEW.md) — the opt-in pandas adapter, its fields and evidence rules
- [Discourse-theory terminology → field map (#370, December 2026)](DISCOURSE_THEORY_TERMINOLOGY_MAP.md)
- [Researcher guide: from source to reviewed interpretation](methods/phase1_researcher_guide.md)
- [Research method guide — from one record to a reviewed claim](methods/RESEARCH_METHOD_GUIDE.md)
- [Critical AI Studies analysis](methods/critical_ai_studies.md)
- [DNA-compatible statement coding](methods/dna_compatibility.md)
## Design records and frozen reference material
- [Canonical discourse-theory sources and Stage 2 proposal (#779)](proposals/CANONICAL_DISCOURSE_THEORY.md)
- [Stage 2 discourse analysis v2: prompt, glossary, memo claims and graph projections (#782)](proposals/STAGE2_DISCOURSE_ANALYSIS_V2.md)
- [FI and EU Stage 1 source readings](proposals/FI_EU_STAGE1_SOURCES.md)
- [EP24 interoperability: Stage 0–1 (#866)](proposals/EP24_STAGE1_NLP_INTEROPERABILITY.md)
- [Finnish and EU political-science resource index (#785)](references/FI_EU_POLITICAL_SCIENCE_INDEX.md)
- [Issue #372 — upstream port inventory (Multimodal → AI26 Data-Analysis)](design/ISSUE_372_UPSTREAM_PORT_INVENTORY.md)
- [Legacy `puhti_frame.py` prompts](legacy_ep24_prompts/puhti_frame_prompt.md)
- [Legacy `puhti_populism.py` prompt](legacy_ep24_prompts/puhti_populism_prompt.md)
- [Legacy `puhti_postprocess.py` prompt](legacy_ep24_prompts/puhti_postprocess_prompt.md)
- [Legacy `puhti_summary.py` prompts](legacy_ep24_prompts/puhti_summary_prompt.md)
## Cross-cutting notes
- [Repository map: paths and responsibilities](REPOSITORY_MAP.md)
- [Code and Markdown inventory and per-file documentation triage](CODE_AND_MARKDOWN_INVENTORY.md)
- [Repository navigation for human maintainers](REPOSITORY_GUIDE.md)
- [LaclauGPT Coding Style](CODING_STYLE.md)
---
**Human-in-the-loop editing note.** This Markdown is written collaboratively by the collective intelligence
assemblage **Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet**. The working formula is
**AI = Human + LLM + Language + Internet**. Tomi Toivio remains responsible for scientific decisions and
final text; agent contributions are proposals subject to human review.
LaclauGPT
- [Ontology mapping: legacy EP24, imported social semiotics and our Stage 1 terminology (#228)](ONTOLOGY_MAPPING.md)
- [Private source view for the two phases (#866)](ONTOLOGY_VIEW.md) — the opt-in pandas adapter that converts EP24 frames and incoming posts to the shared two-phase view, with the field and evidence rules it must not lose
- [Core scientific stages: review specification (#293)](CORE_STAGES_ONTOLOGY_REVIEW.md) — draft, not locked: the narrative-first Stage 2 and core ontology proposal awaiting Tomi's approval
- [Core prompts and ontology: the index, and what it cannot promise (#359)](CORE_PROMPTS_AND_ONTOLOGY.md) — every versioned prompt the canonical stages load, the ontology authorities per layer, and the guard that keeps this list true
