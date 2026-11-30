# AI26 Step 0 relevance gate (#597)

The distributed AI26 worker evaluates text before staging or calling analysis
steps. It uses local Ollama `d3:4b` via `/v1/systemone`, requiring Ollama
0.40.9 or newer. The gate is **disabled by default**. Neither the worker nor seeding consults the
ledger or calls the decision model unless `LACLAUGPT_STEP0_REQUIRED=1`.
Do not enable on Laskin until the exact model is callable through the typed endpoint
and a human-labelled audit supports the inclusion rubric. The model being listed
in Ollama is not sufficient. Set `LACLAUGPT_STEP0_HOST` to the local endpoint serving
the decision model; the default is loopback port 11434, independent of chat inference.

For a bounded, read-only audit after the endpoint becomes available:

```bash
python scripts/run_ai26_step0.py --limit 20
```

The batch audit shares the worker classifier; it cannot write decisions or modify
Collection handoffs. Undecided records are seeded normally; when enabled, the
worker classifies before analysis and only a successful relevant decision proceeds. The versioned `ai26.relevance:v1` prompt follows Paper 1; source
affiliation is context, not a downstream ideology assignment.

The Mongo sidecar `ai26__relevance_decisions` is Analysis-owned. Its unique key
combines project, immutable handoff key, rubric SHA and model tag. It contains
the source URL, label, probabilities, per-window state hashes, prompt provenance,
timestamp, processing status, model choice probability, consistency and review triage. No canonical record schema change is required.
A non-relevant decision is terminal for that key and never writes a downstream
analysis result. Existing raw data and previous analysis outputs are unchanged.
Provider failures are retryable rather than exclusions. Reclassification uses
a new rubric version or explicitly removes the corresponding sidecar decision
after exporting it for audit; do not delete source records. Old raw-record relevance fields from the former batch implementation are not consulted by the worker. Existing prior exclusions in raw handoffs require a separately reviewed migration.

Existing completed downstream results are not retroactively invalidated by
this gate. Historical reclassification and reconciliation with existing results
require a separately scoped migration. AUTHOR/DAY contextual reevaluation,
verified source registry metadata and model digest capture require further
integration. A parent URL is not itself reply evidence. Test model recall using
a manually reviewed multilingual sample before production rollout; mocked tests
do not validate the model's scientific judgement. Do not claim Laskin deployment
without an actual local API and Mongo verification.
