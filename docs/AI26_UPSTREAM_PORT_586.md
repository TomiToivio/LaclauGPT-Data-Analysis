> **Publication status:** Phase labels in this document are historical; the former phase roadmap is retired. Current research is not phase-gated. See the umbrella [publication policy](https://github.com/TomiToivio/LaclauGPT/blob/main/AGENTS.md).

# AI26 #586 incremental port

Target baseline: 2553948; upstream: 5e75f27 (previous #437 audit: 858f383).
See AI26_UPSTREAM_SYNC_437.md and AI26_UPSTREAM_PORT_AUDIT.md for the earlier inventory.

| EP24 candidate | AI26 disposition |
|---|---|
| #426 #420 #430 #431 | Existing separate DNA/SNA modules, canonical contracts and shared helpers; no scientific rewrite. |
| #403 #409 | Existing structured-output budget ladder and truncation errors; test_ai26_upstream_step7_step8_regressions.py. |
| #402 #408 #410 | Existing claim/lease and bounded provider retry; distinct from mutable EP24 rows. Video current output replaced on retry. |
| #401 #407 | Graph identity uses source URL; offline bundle audit already ported in #440. |
| #378 #396 #399 #404 | AI26 provider routing and configured Ollama endpoint; EP24 Slurm, pulls and model tags not applicable. |
| #397 #398 | Keep original source URL, media reference and original timestamps; sampled video output separately namespaced. |
| #411 #413 #429 | Existing stage registry, prompt library and shared stage modules; video now has a module. |
| post-7dc4b10 rclone, Qwen preprocessing and Slurm interpreter | EP24-specific infrastructure, not needed on AI26. |
| 87c4fbe / cf00945 | bounded generation context already present in structured-output layer; DNA auxiliary compaction requires separate review. |

## Dormant media

The top-level project setting `media_analysis_enabled: false` is the default, including
when missing from an older runtime profile. Do not change it on Laskin. The gate is
checked before media staging and preprocessing, and before frame/video invocation.
The historical multimodal descriptive summary remains unchanged.

A future explicitly approved private configuration can set the flag to literal true.
Use already local media, a vision-capable provider/model and ffmpeg/ffprobe on PATH.
Video performs ordered visual sampling across the clip, not native full-motion or
audio inference. No EP24 scroll-trim policy is imported. Results are provisional
descriptive proposals in the existing stage_outputs map (no canonical schema version
change). Summary receives them through the existing previous-analysis envelope.
No EP24 data was accessed. Laskin live verification remains outstanding.

## Follow-up verification (baseline 6cbf9d9, upstream 5e75f27)

- Frame: require a local attachment for opt-in AI26 observations; record missing
  media instead of eliciting a text-only visual proposal. Current frame/video
  proposals are reset on reruns; historical model-run provenance is retained.
- The contextual entry point also honors explicit media opt-in, before calling
  preprocessing or frame analysis. The ordinary Phase 1 entry point continues
  to default to text-only processing.
- Regression coverage: test_issue_586_dormant_media.py (missing frame, disabled
  contextual entry, stale success on decode failure, invalid structured output,
  synthetic silent MP4 and timestamp sampling); test_ai26_multimodal_preanalysis.py
  (explicit opt-in with local synthetic frame). Stage registry/dry-run and
  documentation index tests now reflect the implemented but dormant Video stage.
- Shared contract verifier: passed (canonical identity, review state, schema,
  storage selectors, adapter round trips).
- Native full-motion/audio inference remains unimplemented: sampled temporal
  evidence is explicitly labelled visual-only. No production activation,
  Laskin access, model download, EP24 research data or scientific-step change.
