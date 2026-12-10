# Stage 1 v2 activation preparation (#853)

Owner accepted the proposal in #783. The six instruction bodies (common plus five steps)
are now packaged as stage1.*:v2 resources. Original proposal documents, explanatory
notes, historical prompts and runtime defaults are unchanged. Only the two template
placeholders were adapted to PromptLibrary syntax. The renderer returns both resource
hashes and the exact combined rendered hash.

## Remaining activation and handoff gates

- Explicitly authorize the specific locked step integrations and changed runtime prompt
  selection; do not infer authorization for a different scientific method or Stage 2.
- Make the host own the assets and evidence manifest before Step 4. Use stable IDs bound
  to source revision; distinguish supplied transcript from ASR, translation, audio and
  image regions. Do not invent observations from descriptions. Evidence IDs must resolve
  to actual accessible assets. Preserve unavailable/failed assets without claiming evidence.
- The current run_pipeline.py sends requested seek offsets to Step 3, not measured
  presentation timestamps. Obtain actual decoded frame PTS before creating measured
  frame evidence. Failed extraction is not evidence; do not relabel requested time.
- Pass the trusted manifest into Step 4 and Step 5; Step 5 already has a manifest-aware
  interface. Validate against stage1_output.validate_handoff and retain the frozen analysis.
- Validate Stage 2 consumption of evidence IDs and origins without changing locked
  Stage 2. Compare graph/RDF traces back to original source and revision.
- Synthetic cases: text-only; transcript-only with no acoustic assertions; audio-only;
  ordered stills; video with distinct requested/measured times; missing/failed assets;
  contradictory caption and speech; unresolved or fabricated IDs rejected.
- Coordinate actual authorized host tests with #745. No Phase 3 invocation, EP24 cloud
  transfer, automatic deployment or production changes. Record actual test evidence
  privately, not source content in this public repository.

Current change prepares versioned resources only, not runtime activation.
Synthetic resource tests are added; execution and live validation remain outstanding.

Collaborative revision: Tomi Toivio + LaclauGPT + Language + Internet.

LaclauGPT
