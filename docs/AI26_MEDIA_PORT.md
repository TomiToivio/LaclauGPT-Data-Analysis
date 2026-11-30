# AI26 local media observations (#586)

Live AI26 consumes text, including supplied transcripts. The distributed worker and Laskin text runner skip frame and video inference by default. Neither requires FFmpeg, a vision provider, object storage, or a model pull for text. Collection owns future acquisition.

For an isolated future run with approved local media, set the project master switch media_analysis_enabled to literal true. Use the two boolean project settings below to run either stage independently (both default to true behind the master switch). Install the vision extra for still-image validation. The corresponding model override selects a locally installed vision-capable model. Leave flags unset in live profiles.

| Capability | Flag | Model override | Implementation and evidence |
|---|---|---|---|
| Frame | frame_analysis_enabled | LACLAUGPT_AI26_FRAME_MODEL | stages/frame.py uses the existing multimodal.system and multimodal.frame_analysis v2 resources. Each request receives one still or sampled frame, including OCR when legible. |
| Video | video_analysis_enabled | LACLAUGPT_AI26_VIDEO_MODEL | stages/video.py uses prompts/multimodal/video_analysis_v1.md. One request receives ordered images spanning one local clip. |

FFprobe reads duration and FFmpeg seeks to six equally spaced positions over each clip starting at zero. Timestamps denote requested source seek positions. The model can describe changes between samples. Audio and events between samples are outside its coverage. A video needs at least two samples for temporal comparison. Temporary JPEGs expire after analysis. Canonical source references, sample positions, actual model and provisional observations survive under intermediate.stage_outputs.ai26_frame and ai26_video. These are additive fields in the existing extensible stage output map. Older records need no migration. Summary consumes observations through the budgeted previous-analysis section.

## Incremental upstream audit

Built on the initial #588 port at 6cbf9d9. Original target base 2553948c2470d9cc388abc5e57319d6c8550094c. Compared upstream main 5e75f277c6ab679554a848e1c78a225fa353dc1e to the #437 sync at 858f383, including the #586 starting point 7dc4b104. See AI26_UPSTREAM_SYNC_437.md and AI26_UPSTREAM_PORT_435.md for the earlier provider and claim audits. Paths below are in the Analysis package or tests directory.

| Upstream | Stage and AI26 disposition | Regression or inspection |
|---|---|---|
| #378, #396, #399, #404 | Model/preflight. Keep local Ollama, per-request model resolution and existing worker preflight. Cluster pull locks are EP24-only. | test_issue_372_worker_preflight.py |
| #397, #398 | Preprocess/frame/video. Adapt preservation of source identity and separate namespaces. Use AI26 handoff/claim identity for resume. Use isolated local sampling in place of vLLM preprocessing. | test_issue586_ai26_visual.py, test_collection_handoff_contract.py |
| 7dc4b104..5e75f277 Step 3 launcher, rclone, Qwen and Python changes | Video. EP24-only launcher dependencies. AI26 has no Slurm child or private object fetch in its observation stage. | test_issue586_ai26_visual.py |
| #403, #409, 87c4fbe, cf00945 | Summary/discourse and supported projections. Existing prompt-envelope budget, reserved generation context, truncation detection and bounded retry. EP24 DNA auxiliary fields remain upstream. | test_ai26_upstream_step7_step8_regressions.py |
| #402, #408, #410 | Postprocess and projections. AI26 retains prior successful DNA with explicit failure provenance. A successful abstention replaces stale statements. Current media results are replaced on each attempt. | test_ai26_upstream_435_stale_outputs.py, test_issue586_ai26_visual.py |
| #420, #425, #426, #430, #431 | DNA/SNA. Existing separate AI26 projection modules. EP24 extraction and shared CSV helpers stay upstream. Enabling new scientific stages requires separate approval. | test_ai26_upstream_435_stale_outputs.py, test_issue_341_stage_registry.py |
| #401 | RDF and knowledge graph. Replace the placeholder resource namespace and reject explicit .example hosts when minting identities. Existing exports retain historical URIs. Rebuild a complete projection before combining it with new output. Canonical source URLs are unchanged. | test_rdf.py, test_knowledge_graph.py |
| #407 | Export. Retain AI26 identity, evidence offset and review-export audit. EP24 manifest format is project-specific. | test_ai26_review_export_audit_444.py |
| #411–419, #421–424, #428, #429 | Researcher navigation, prompt catalogue, orphan removal and cleaner policy. Keep AI26 registry and prompt map, update frame/video entries. Orphan deletions and duplicate upstream cleaners are EP24-only. | test_issue_341_stage_registry.py, test_issue_341_step_dry_run.py |
