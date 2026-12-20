# Core prompts and ontology: the index, and what it cannot promise

This file is an **index**. Every row names a file that is the authority for what it describes; the sentence
here is not. It exists because the P0 acceptance criterion for #359 asks for the exact versioned prompts,
the ontology definitions and the crosswalk to be documented, and because an agent reading a stage wants to
know which prompt text it is actually sending.

Generated from the tree on 2026-12-15: **55 prompt files**, of which 13 are referenced by a
canonical stage module, 17 are referenced elsewhere in `src`, and 25 carry no literal
reference in `src` at all.

## 1. Prompts the canonical stages load

`ep24_compat/roundtrip.py` and the Stage 0-2 pipeline load these by id and version. Each row was verified to
resolve through `PromptLibrary.load` when this file was generated.

| prompt id | version | file |
|---|---|---|
| `laclau.discourse_analysis` | `v1` | `src/laclaugpt_data_analysis/prompts/laclau/discourse_analysis_v1.md` |
| `laclau.discourse_analysis` | `v2` | `src/laclaugpt_data_analysis/prompts/laclau/discourse_analysis_v2.md` |
| `laclau.discourse_analysis` | `v3` | `src/laclaugpt_data_analysis/prompts/laclau/discourse_analysis_v3.md` |
| `laclau.system` | `v1` | `src/laclaugpt_data_analysis/prompts/laclau/system_v1.md` |
| `multimodal.frame_analysis` | `v1` | `src/laclaugpt_data_analysis/prompts/multimodal/frame_analysis_v1.md` |
| `multimodal.frame_analysis` | `v2` | `src/laclaugpt_data_analysis/prompts/multimodal/frame_analysis_v2.md` |
| `multimodal.summary_analysis` | `v1` | `src/laclaugpt_data_analysis/prompts/multimodal/summary_analysis_v1.md` |
| `multimodal.summary_analysis` | `v2` | `src/laclaugpt_data_analysis/prompts/multimodal/summary_analysis_v2.md` |
| `multimodal.summary_analysis` | `v3` | `src/laclaugpt_data_analysis/prompts/multimodal/summary_analysis_v3.md` |
| `multimodal.system` | `v1` | `src/laclaugpt_data_analysis/prompts/multimodal/system_v1.md` |
| `multimodal.system` | `v2` | `src/laclaugpt_data_analysis/prompts/multimodal/system_v2.md` |
| `multimodal.video_analysis` | `v1` | `src/laclaugpt_data_analysis/prompts/multimodal/video_analysis_v1.md` |
| `multimodal.video_analysis` | `v2` | `src/laclaugpt_data_analysis/prompts/multimodal/video_analysis_v2.md` |

The stage-to-id mapping itself lives in code, not here: `src/laclaugpt_data_analysis/stages/prompt_map.py`
(`phase1_preanalysis_prompt_ids`). Versions are chosen at the call site — for example the summary task is
`v3` under the AI26 profile and `v2` otherwise — which is why this table lists versions rather than promising
one per stage.

## 2. Prompts referenced elsewhere in `src`

Loaded by Stage 1, the studies layer or a strategy rather than by `stages/`:

- `src/laclaugpt_data_analysis/prompts/ai26/relevance_v1.md` (`ai26.relevance` `v1`)
- `src/laclaugpt_data_analysis/prompts/ai26/relevance_v2.md` (`ai26.relevance` `v2`)
- `src/laclaugpt_data_analysis/prompts/critical_ai/analysis_v1.md` (`critical_ai.analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/critical_ai/system_v1.md` (`critical_ai.system` `v1`)
- `src/laclaugpt_data_analysis/prompts/dna/statement_coding_system_v1.md` (`dna.statement_coding_system` `v1`)
- `src/laclaugpt_data_analysis/prompts/dna/statement_coding_v1.md` (`dna.statement_coding` `v1`)
- `src/laclaugpt_data_analysis/prompts/laclau/document_analysis_v1.md` (`laclau.document_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/laclau/frame_analysis_v1.md` (`laclau.frame_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/laclau/summary_analysis_v1.md` (`laclau.summary_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/luhmann/extraction_v1.md` (`luhmann.extraction` `v1`)
- `src/laclaugpt_data_analysis/prompts/parliamentary/evidence_v1.md` (`parliamentary.evidence` `v1`)
- `src/laclaugpt_data_analysis/prompts/periodic_summary/narrative_v1.md` (`periodic_summary.narrative` `v1`)
- `src/laclaugpt_data_analysis/prompts/stage0/relevance_v1.md` (`stage0.relevance` `v1`)
- `src/laclaugpt_data_analysis/prompts/stage1/common_v2.md` (`stage1.common` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/common_v3.md` (`stage1.common` `v3`)
- `src/laclaugpt_data_analysis/prompts/studies/extension_v1.md` (`studies.extension` `v1`)
- `src/laclaugpt_data_analysis/prompts/studies/relevance_v1.md` (`studies.relevance` `v1`)

## 3. Prompts with no literal reference in `src`

Present in the package, and **not proven dormant**: an id can be assembled at runtime, and a prompt can be a
deliberate historical record. What is true is narrower — no `src` file contains this id as a literal.

- `src/laclaugpt_data_analysis/prompts/ai26/ep24_compat_targeted_sentiment_v1.md` (`ai26.ep24_compat_targeted_sentiment` `v1`)
- `src/laclaugpt_data_analysis/prompts/ai26/ep24_compat_typed_extraction_v1.md` (`ai26.ep24_compat_typed_extraction` `v1`)
- `src/laclaugpt_data_analysis/prompts/context/research_v1.md` (`context.research` `v1`)
- `src/laclaugpt_data_analysis/prompts/ep24/frame_analysis_v1.md` (`ep24.frame_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/ep24/frame_analysis_v2.md` (`ep24.frame_analysis` `v2`)
- `src/laclaugpt_data_analysis/prompts/ep24/laclau_analysis_v1.md` (`ep24.laclau_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/ep24/laclau_analysis_v2.md` (`ep24.laclau_analysis` `v2`)
- `src/laclaugpt_data_analysis/prompts/ep24/postprocess_v1.md` (`ep24.postprocess` `v1`)
- `src/laclaugpt_data_analysis/prompts/ep24/summary_analysis_v1.md` (`ep24.summary_analysis` `v1`)
- `src/laclaugpt_data_analysis/prompts/ep24/summary_analysis_v2.md` (`ep24.summary_analysis` `v2`)
- `src/laclaugpt_data_analysis/prompts/ep24/translation_v1.md` (`ep24.translation` `v1`)
- `src/laclaugpt_data_analysis/prompts/hungary26/laclau_palonen_v1.md` (`hungary26.laclau_palonen` `v1`)
- `src/laclaugpt_data_analysis/prompts/hungary26/multimodal_evidence_v1.md` (`hungary26.multimodal_evidence` `v1`)
- `src/laclaugpt_data_analysis/prompts/stage1/comparative_enrichment_v1.md` (`stage1.comparative_enrichment` `v1`)
- `src/laclaugpt_data_analysis/prompts/stage1/image_and_frame_v2.md` (`stage1.image_and_frame` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/image_and_frame_v3.md` (`stage1.image_and_frame` `v3`)
- `src/laclaugpt_data_analysis/prompts/stage1/nlp_interoperability_v1.md` (`stage1.nlp_interoperability` `v1`)
- `src/laclaugpt_data_analysis/prompts/stage1/preprocess_transcribe_v2.md` (`stage1.preprocess_transcribe` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/preprocess_transcribe_v3.md` (`stage1.preprocess_transcribe` `v3`)
- `src/laclaugpt_data_analysis/prompts/stage1/semiotics_and_discourse_v2.md` (`stage1.semiotics_and_discourse` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/semiotics_and_discourse_v3.md` (`stage1.semiotics_and_discourse` `v3`)
- `src/laclaugpt_data_analysis/prompts/stage1/structured_output_v2.md` (`stage1.structured_output` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/structured_output_v3.md` (`stage1.structured_output` `v3`)
- `src/laclaugpt_data_analysis/prompts/stage1/video_in_time_v2.md` (`stage1.video_in_time` `v2`)
- `src/laclaugpt_data_analysis/prompts/stage1/video_in_time_v3.md` (`stage1.video_in_time` `v3`)

## 4. Ontology definitions and their authorities

| Layer | Authority | Note |
|---|---|---|
| capture | [`schemas/`](../schemas) in the hub and `docs/` Schema.org alignment | platform fields are metadata, never analysis concepts |
| enrichment | `TomiToivio/LaclauGPT/schemas/ontology_layers.v1.yaml` (hub) | authority ids enrich, they do not merge identities |
| Phase 1 (multimodal social semiotics, Kress and van Leeuwen) | `src/laclaugpt_data_analysis/prompts/stage1/semiotics_and_discourse_v3.md` | representation, interaction, composition, modality, cohesion |
| Phase 2 (Laclau and Mouffe discourse theory) | `src/laclaugpt_data_analysis/analysis/demand_roles.py` and [`docs/STAGE2_DEMAND_ROLES.md`](STAGE2_DEMAND_ROLES.md) | scope needs a chain of >= 2 demands; satisfaction needs a span and a source; abstention is a verdict |
| EP24 compatibility envelope | `src/laclaugpt_data_analysis/ep24_compat/contract.py`, `roundtrip.py` | the historical payload is carried, never normalised |
| Phase 3 (optional strategies) | `analytical_strategies/` and `docs/` per strategy | never required by the core; disabled by default |

The cross-layer order and the "a later layer may add an assertion, never overwrite a source field" rule are
stated once, in the hub: `TomiToivio/LaclauGPT/docs/ontology/UNIFIED_LAYERS.md`.

## 5. The EP24 crosswalk lives in the private repository

`EP24_TO_UNIFIED.md`, `EP24_LEGACY_PROFILE.md` and `ONTOLOGY_MERGE_PLAN.md` are under
`LaclauGPT-Private/analysis/ep24_reprocess/ontology/`. They are not reproduced here: the crosswalk is derived
from real corpus material, and this repository is public (owner rule 2026-12-15). This file names them; it
does not copy them.

## 6. Version hashes are recorded per run, not frozen here

Every processed record carries `analysis.model_runs[]`, and each run carries `prompt_resources[]` with
`prompt_id`, `prompt_version`, `prompt_sha256` and `prompt_path`, plus `rendered_prompt_sha256` for the
assembled prompt. Verified on a synthetic run 2026-12-15.

A hash written into this document would be a claim that rots the first time a prompt is edited; the run's own
provenance is the authority, and it travels with the result instead of with the documentation.

## 7. Examples and counterexamples: where they live

- **Positive examples** are inside the prompt files named in section 1 — the prompt is the authority for how a
  stage asks its question.
- **Negative cases** are in tests, because that is where they can fail:
  `tests/test_issue935_demand_roles.py` (a demand that left its chain; silence is not refusal),
  `tests/test_issue359_registry_unknown_ids.py` (an unknown id, a contradiction, a scope mismatch),
  `tests/test_issue359_invalid_json_resilience.py` (what the repair pass fixes and what it does not).
- **The EP24 crosswalk's worked examples are private** (section 5). They are derived from corpus material.

## 8. Configuration that changes core behaviour

Named so a reader knows the surface; the semantics belong to the file beside each name, and the guard checks
that every name below still exists in `src/`.

| variable | read by |
|---|---|
| `LACLAUGPT_MERGE_REGISTRY`, `LACLAUGPT_MERGE_REGISTRY_SHA256` | `merge_registry.py` (fail-closed canonicalisation) |
| `LACLAUGPT_AI26_REQUIRE_EVIDENCE` | `evidence_gate.py`, `stages/runner.py` |
| `LACLAUGPT_JSON_REPAIR` | `llm/structured_output.py`, `llm/json_repair.py` |
| `LACLAUGPT_STRUCTURED_NUM_PREDICT`, `LACLAUGPT_STRUCTURED_NUM_CTX`, `LACLAUGPT_MAX_STRUCTURED_NUM_PREDICT` | `llm/structured_output.py` (the output-budget ladder) |
| `LACLAUGPT_AI26_FRAME_MODEL`, `LACLAUGPT_AI26_VIDEO_MODEL` | `stages/ai26_visual.py` (per-stage model override) |

## 9. What the guard checks, and what it cannot

`tests/test_issue359_prompt_inventory_doc.py` asserts that

- every file under `prompts/` appears in this document — a new prompt cannot be added silently;
- every documented prompt id and version resolves through `PromptLibrary.load`, and its resolved path is the
  one written here;
- every path this document names as an authority exists.

It cannot tell you whether a stage *should* use the version it does, whether a prompt's text still matches the
theory it claims, or whether a listed-but-unreferenced prompt is history or a bug. Those remain review
questions, and this document says so rather than implying completeness it does not have.

## 7. Optional method audit · #963 and #986

The default path is technical preprocessing, multimodal social semiotics and discourse theory.
Basic graphs, normalization, evidence links and structured validation support that path. No
additional CDA stage is selected. On the synthetic text fixture the provider receives two
core requests. Media handling has its own input-dependent calls.

| Surface | Audit finding and boundary |
|---|---|
| Prompts and ontology | The stage prompt map and the existing ontology stay unchanged. DNA and Critical AI load their modules and prompts inside separate optional calls. A missing dependency or failed call records a method-specific failure. |
| Codebooks | Public example vocabularies contain terms for possible interpretations. A tag, seed or matching word cannot select a method or authorize access. |
| Dependencies | The base package declares Pydantic, PyYAML, feedparser and requests. The strategy runner uses separate settings, versioned results and storage. The 14 example settings files reviewed have analysis disabled, including separate graph and spatial switches. |
| Compatibility | Existing proposal and projection fields, including imaginary candidates and the formula-of-populism compatibility object, remain part of the scientific contract. Their presence does not certify a separate strategy run. Changing their scientific meaning or removing them requires independent owner review. The legacy envelope preserves existing values including explicit nulls. |
| Optional results | DNA statements use the DNA stage namespace and schema version. Critical AI has its own stage and version. Strategy results carry strategy name, version and schema version. Check failure receipts before using any retained result. |

Select an adapter with a JSON object such as
`{"analysis":{"dna_statement_coding":{"enabled":true}}}`.
Use a literal boolean inside the object. The canonical runner also retains its historical
`analysis_phase` gate (at least 2). The contextual adapter retains the older top-level
object when the nested key is absent. Neither selector grants permission to use data.
When both methods are selected, DNA runs first. Critical AI can still run after a DNA failure.

The DNA adapter accepts a nonblank speaker `name` as `label` on a person or organization.
It compares trimmed text exactly and rejects conflicts. It never infers an actor from an ID,
a concept or the document author. A standalone statement requires a speaker. A batch converts
only that specific absence to a numbered abstention and retains the original row positions
for statement IDs. Other validation failures remain errors.

Synthetic verification from the repository root:

```sh
PYTHONPATH=src python -m pytest tests/test_issue949*.py tests/test_issue986_speaker_alias.py tests/test_issue_325_taxonomy_tolerance_scope.py tests/test_issue359*roundtrip.py tests/test_issue_75_contextual_entrypoint.py
```

Collaboratively maintained by Tomi Toivio + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!
