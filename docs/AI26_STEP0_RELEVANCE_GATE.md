# AI26 Step 0: the local relevance gate (#597)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](stage0/EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](stage0/EU_PARLIAMENTARY_ARENA.md).


Before analysis steps 1–9, every collected item is classified `relevant` or `non_relevant` by a local decision model through Ollama's typed `/v1/systemone` endpoint. Only relevant items reach the pipeline. Excluded items stay in the store with the decision that excluded them.

## The worker gate

The distributed AI26 worker evaluates text before staging or calling analysis
steps. It uses local Ollama `d3:4b` via `/v1/systemone`, requiring Ollama
0.40.9 or newer. The gate is **disabled by default**. Neither the worker nor seeding consults the
ledger or calls the decision model unless `LACLAUGPT_STEP0_REQUIRED=1`.
Do not enable on Laskin until the exact model is callable through the typed endpoint
and a human-labelled audit supports the inclusion rubric. The model being listed
in Ollama is not sufficient. Set `LACLAUGPT_STEP0_HOST` to the local endpoint serving
the decision model; the default is loopback port 11434, independent of chat inference.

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

## Running the batch pilot

For a bounded, read-only audit after the endpoint becomes available, use the dry run (`--limit 20`); it prints decisions and writes nothing.

```bash
python scripts/run_ai26_step0.py --check                   # activation preflight, no Mongo/write
python scripts/run_ai26_step0.py --limit 20                 # dry run, prints decisions
python scripts/run_ai26_step0.py --limit 20 --apply         # writes decisions + handoff
python scripts/run_ai26_step0.py --reclassify --apply       # re-decide after a rubric change
```

`--check` checks that the configured host advertises the exact model **and** that `/v1/systemone`
exists. It does not load the model, read Mongo or classify a record; it exits `2` when Step 0 cannot
be activated. The worker runs the same preflight when `LACLAUGPT_STEP0_REQUIRED` is on, and refuses
to start rather than silently skipping or excluding records.

| setting | default | meaning |
| --- | --- | --- |
| `LACLAUGPT_STEP0_HOST` | `http://127.0.0.1:11434` | Ollama host serving the decision model |
| `LACLAUGPT_STEP0_MODEL` | `d3:4b` | the model the issue names |
| `LACLAUGPT_STEP0_REQUIRED` | unset | `1` makes the worker refuse records without a positive decision |

## What a decision records

The record gains a `relevance` block, and the handoff changes:

```
relevance.label            relevant | non_relevant
relevance.probabilities    per-option model probabilities
relevance.confidence       the model's own confidence (NOT validated accuracy)
relevance.consistent       did `choice` also have the highest probability?
relevance.needs_review     failed, confidence < 0.60, or inconsistent — the audit's triage line
relevance.model            d3:4b
relevance.rubric_version   ai26-step0-v1
relevance.decided_at       timestamp
relevance.input_tokens     what the decision cost
relevance.chunks[]         per-chunk answers when the text was split
```

```
relevant      → handoff.status = ready       (the item may run steps 1–9)
non_relevant  → handoff.status = excluded     reason = step0_non_relevant   (record retained)
failed        → handoff untouched, relevance.status = failed                 (pending, retryable)
```

## The rules that matter more than the model

- **A failure is never a non-relevant label.** An unreachable Ollama, an HTTP error, a malformed
  answer or a label outside the rubric leaves the item *pending*. Defaulting a failure to exclusion
  would shrink the corpus along whatever happened to be flaky that night.
- **Exclusion is reversible.** `--reclassify` re-decides items whose rubric version differs from the
  current one, and a flip back to `relevant` lifts the Step 0 exclusion *only* — other exclusion
  reasons (the publication floor, wrong-account quarantine) are left untouched.
- **Long documents are chunked, not truncated.** Text beyond the state budget is split, each chunk is
  classified, and a qualifying chunk qualifies the document. A failure in any reached chunk fails the
  item rather than labelling half a document.
- **Context is trusted metadata.** Author, verified affiliation, arena, title, parent URL and quoted
  text come from collection provenance; an AI association is never inferred from a username. Arena is
  sampling provenance, not a person-level label; the publication boundary is described in
  [`AI26_ARENA_PRIVACY_BOUNDARY.md`](AI26_ARENA_PRIVACY_BOUNDARY.md).
- **Enforcement is in the query, not in a script's goodwill.** With `LACLAUGPT_STEP0_REQUIRED=1`, the
  worker's handoff query gains `relevance.label = relevant`, so an undecided or failed record cannot
  be claimed by any execution path that uses it.

## Measured on Laskin, 2026-11-30

Environment, verified rather than assumed:

```
Ollama 0.40.17  (model card requires 0.40.9+)
model d3:4b, 5.8 GB, digest 2c571f91caf6…
GPU placement: GPU 0 had 324 MiB free (another tenant's job), so the gate ran on GPU 1 (32 GB free)
endpoint: /v1/systemone, choice question with two criteria
```

Pilot over 120 live AI26 records, dry run, no writes:

```
decided          120      failed 0
relevant          61
non_relevant      59
mean confidence   0.468
inconsistent       0      (choice always agreed with the highest probability)
needs_review      75      (62 % fell below the 0.60 confidence line)
time              31.1 s total, 0.26 s/item warm; ~9.5 s cold start (model load)
tokens            87,666 input
```

**The finding that matters is the confidence distribution.** Two thirds of the items were decided
with model confidence below 0.60, and the mean is 0.468 — barely above chance on a two-option
question. `d3:4b` is fast and it returns clean probabilities, but this sample does not support
treating its label as a trustworthy corpus boundary on its own. `needs_review` exists so that the
human audit the issue asks for starts from a ranked list instead of from 120 unmarked decisions.

Spot check of the decisions themselves (not a validated measurement, just the reviewer's eye on 24
items): X posts about Suleyman's essay, TESCREAL and an RSI rumour were included; Finnish posts about
a Russian missile found on a beach and Stubb's sabotage warnings were excluded; product spam was
excluded. One borderline inclusion was a book-promotion page ("Deceiving the Sky…") that the model
put in `relevant` at confidence 0.03 — a case `needs_review` would have caught.

**What is not measured, and must not be claimed:** precision and recall against a human-labelled
sample. That needs a reviewer to label a stratified set (Finnish/English × AI discourse / indirect
actor politics / excluded / borderline), which is Tomi's call on research time, not something the
agent can do honestly by grading its own outputs.

## Not done, deliberately

- **No decision has been applied to the live corpus** (`--apply` was not used) and
  `LACLAUGPT_STEP0_REQUIRED` is not set on the deployment. Enforcing a gate with the confidence
  distribution above would exclude roughly half the corpus on the strength of a model that is not
  yet validated; that decision belongs to the study owner.
- No change to EP24, no multimodal analysis, no cloud inference: the gate is local and text-only.
- Step 0 is not wired into the AUTHOR/DAY documents beyond the per-post decision it inherits
  (`author_day.eligibility` already reads `handoff.status`), so aggregation cannot erase a decision.

---

**Human-in-the-loop editing note.** This Markdown is written collaboratively by the collective
intelligence assemblage **Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet**.
The working formula is **AI = Human + LLM + Language + Internet**. Tomi Toivio remains responsible
for scientific decisions and the final text; agent contributions are proposals subject to human
review.

LaclauGPT
