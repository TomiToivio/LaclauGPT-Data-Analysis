# Stage 0 switches, review UI, dispatch guards and classifier comparison (#273)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](stage0/EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](stage0/EU_PARLIAMENTARY_ARENA.md).


Stage 0 can *look*, *judge* and *act*. Those are three permissions, so they are three switches.

## The switches

| Variable | Default | What it allows |
| --- | --- | --- |
| `LACLAUGPT_STAGE0_ENABLED` | off | Stage 0 runs at all |
| `LACLAUGPT_STAGE0_MODEL` | empty | a light local model is asked about entities and signifiers (`gemma4:e2b`); empty/`off` = deterministic baseline only |
| `LACLAUGPT_STAGE0_FILTERING` | off | a `hold`/`rejected` decision actually stops a record |
| `LACLAUGPT_STAGE0_DISPATCH` | off | Stage 1 refuses held records at enqueue and at worker start |
| `LACLAUGPT_STAGE0_DEBUG` | **on** | verbose `laclaugpt.stage0.*` logging |

`SwitchState.apply(config)` maps filtering **off** onto the policy's own `enrich_only` mode: the
decision is still computed and the evidence still stored, but the gate approves everything. Switches
only ever *reduce* what Stage 0 does — reading them can turn a strict mode into `enrich_only`, never
the reverse, so a switch cannot silently tighten a gate either.

The test configuration the owner asked for is preprocessing and the model on, filtering off:

```bash
LACLAUGPT_STAGE0_ENABLED=1 LACLAUGPT_STAGE0_MODEL=gemma4:e2b \
LACLAUGPT_STAGE0_FILTERING=0 LACLAUGPT_STAGE0_DISPATCH=0 LACLAUGPT_STAGE0_DEBUG=1
```

## Dispatch guards — two, on purpose

`stage0/guards.py` has `guard_enqueue()` and `guard_worker_start()`, both delegating to
`preflight.check_dispatch` (which owns freshness, approval, security and processing state):

- **at enqueue** — otherwise a held record still becomes a task, and a later worker change starts it;
- **at worker start** — otherwise a message published before a policy change, or re-delivered after a
  retry, is executed by a worker that never saw the check.

The guards normalise what preflight deliberately does not: they dig `stage_0.routing` out of the
record and read the publication time from whichever field the collector actually wrote
(`published_at`, `source.created_at`, `provenance.captured_at`).

Enforcement is implemented and **off**. Turning it on is a separate decision.

One behaviour worth knowing: `preflight` lets a human approval override a relevance *hold* — that is
its documented rule, not a bypass introduced here — while security and the age cutoff are never
overridden.

## The review UI — local, by decision

`tools/stage0_review_ui.py` is a **stdlib HTTP server**, not a Streamlit page and not a deployment:

```bash
LACLAUGPT_MONGODB_URI=… python tools/stage0_review_ui.py --port 8770   # 127.0.0.1 only
```

- It **refuses to bind off loopback**. Held posts are raw research material, so the admin surface
  exists on the workstation and nowhere else: not part of the public demo, not proxied, no deployment
  unit serves it. That is the deployment decision for this phase — local development on NooPunk.
- It lists records whose `stage_0.routing` is `hold`, with language, reason codes and the text.
- Approve/reject writes `review.status`, `review.reviewer`, `review.reviewed_at` and appends to
  `review.history`. Nothing is deleted and an earlier decision is never overwritten silently.
- The page shows a read failure instead of hanging: an admin surface that goes quiet is worse than one
  that says it cannot reach the database.

## Classifier comparison

`tools/stage0_compare.py` compares a classifier with the keyword/signifier baseline on a
**human-labelled** split:

```bash
python tools/stage0_compare.py --split labelled.jsonl \
  --signifiers codebooks/ai26/ai26.v3.yaml --adapter mymodule:score --threshold 0.5
```

- Split: JSONL with `source_id`, `text`, `label` (`relevant`/`irrelevant`), optional `language`. The
  labels are the researcher's; the harness refuses a row whose label is neither.
- Baseline: the deterministic signifier match over the codebook's approved surfaces in both languages
  — the same vocabulary Stage 0 uses, not a straw man.
- Reports precision, recall, F1, accuracy, TP/FP/FN/TN, **per-language recall**, and the adapter's
  recall gain and precision change. **Recall is reported first**: a missed relevant post is an
  invisible hole in the corpus, a false positive is a post a human can later drop.
- The threshold is a parameter, so the recall/precision trade-off is visible rather than assumed.
