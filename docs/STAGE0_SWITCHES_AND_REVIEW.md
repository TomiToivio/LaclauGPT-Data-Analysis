# Stage 0 switches, review UI and classifier comparison (#273)

Three separate things, each with one job. Nothing here is on by default.

## The switches

| Variable | Default | What it does |
| --- | --- | --- |
| `LACLAUGPT_STAGE0_ENABLED` | off | Stage 0 runs at all |
| `LACLAUGPT_STAGE0_OLLAMA` | off | the light local model (`gemma4:e2b`) is asked about signifiers |
| `LACLAUGPT_STAGE0_FILTERING` | off | a `drop` decision is applied; **off** = recorded as `would_drop`, record continues |
| `LACLAUGPT_STAGE0_DISPATCH` | off | Stage 1 refuses held records, at enqueue and at worker start |
| `LACLAUGPT_STAGE0_DEBUG` | **on** | verbose `laclaugpt.stage0.*` logging |

The test configuration the owner asked for is preprocessing and the model on, filtering off:

```bash
LACLAUGPT_STAGE0_ENABLED=1 LACLAUGPT_STAGE0_OLLAMA=1 LACLAUGPT_STAGE0_FILTERING=0 \
LACLAUGPT_STAGE0_DISPATCH=0 LACLAUGPT_STAGE0_DEBUG=1 python …
```

With filtering off, `stage_0.decision` says `drop` while `stage_0.routing` stays `approved` and
`would_drop` is `true` — the gate's opinion is visible in the data before it is allowed to act on it.

Every run logs the settings once, then one line per step: text length, detected language and
confidence, entity count, the model it asked, the signifiers found, and the settle line that shows
decision → routing. That is the point of this phase: read the log, decide whether the gate is good.

## The review UI — local, by decision

`tools/stage0_review_ui.py` is a **stdlib HTTP server**, not a Streamlit page and not a deployment:

```bash
LACLAUGPT_MONGODB_URI=… python tools/stage0_review_ui.py --port 8770   # 127.0.0.1 only
```

- It **refuses to bind off loopback** — held posts are raw research material, so the admin surface
  exists on the workstation and nowhere else. It is not part of the public demo, not proxied, and no
  deployment unit serves it.
- It lists records whose `stage_0.routing` is `hold`, with language, reason codes and the text.
- Approve/reject writes `review.status`, `review.reviewer`, `review.reviewed_at` and appends to
  `review.history`. It never deletes a record, and an existing decision is never overwritten silently
  because the history keeps every entry.
- Deployment decision for this phase: **local development on NooPunk only**. Moving it to a hosted
  admin surface is a separate owner decision, because it would then hold raw research text behind a
  network boundary.

## Classifier comparison

`tools/stage0_compare.py` compares a classifier against the keyword/signifier baseline on a
**human-labelled** split:

```bash
python tools/stage0_compare.py --split labelled.jsonl --signifiers codebooks/ai26/ai26.v3.yaml \
  --adapter mymodule:score --threshold 0.5
```

- Split format: JSONL with `source_id`, `text`, `label` (`relevant`/`irrelevant`), optional `language`.
  The labels are the researcher's; the harness refuses a row whose label is neither.
- The baseline is the deterministic signifier match — the same vocabulary Stage 0 uses, so the
  comparison is against the gate, not against a straw man.
- Reports precision, recall, F1, accuracy, TP/FP/FN/TN, **per-language recall**, and the recall gain
  and precision change of the adapter. **Recall is reported first**, because a missed relevant post is
  an invisible hole in the corpus while a false positive is a post a human can later drop.
- Threshold is a parameter: the recall/precision trade-off is shown, never assumed.

## Stage 1 dispatch enforcement

`stage0/dispatch.py` has two guards, both gated by `LACLAUGPT_STAGE0_DISPATCH`:

- `guard_enqueue()` — a held or rejected record never becomes a task;
- `guard_worker_start()` — a claimed task is re-checked, because a message published before a policy
  change must not be executed by a worker running after it.

A record with **no** `stage_0` block is logged as unprocessed and allowed: refusing it would stop the
pipeline the moment Stage 0 is switched on, and that is a rollout problem, not a held record.

Enforcement is implemented and **off**. Turning it on is a separate decision.
