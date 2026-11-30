# Human review of AI26 agent output (#602)

The issue's bar is explicit: *"evaluate scientific adequacy on a manually reviewed sample independently of
infrastructure tests; mere successful tool calls or fluent prose are insufficient."* This is the apparatus
for that review — sampling, blinding, scoring and the arithmetic of agreement — not the review itself. The
scores only exist once a human fills them in.

## Build a worksheet

```bash
python scripts/agent_review_worksheet.py build items.jsonl --out review/ --size 20 --seed 20261130
```

Items are JSON lines, one agent output each (see the script docstring). `build` writes:

| file | purpose |
| --- | --- |
| `worksheet.csv` | scoring sheet — one row per item, one column per rubric dimension |
| `worksheet.md` | the same items with the rubric printed above them |
| `manifest.json` | the reproducible sample: seed, strata, item ids, `manifest_sha256` |

## What the reviewer sees, and what is withheld

The sheet carries the **question, window, numbers and evidence references**. It does not carry the agent's
prose or its model name:

* a reviewer who reads a confident paragraph scores the paragraph, not the evidence;
* knowing which model produced an output invites scoring the model.

The agent's interpretation stays in the stored record and is revealed after scoring.

Order is shuffled with the same seed, so a reviewer cannot infer recency or rank from position, and a second
run of `build` reproduces the same order.

## The rubric

Six dimensions, each scored 0–4 with anchors written into the worksheet:

`evidence_accuracy` · `coverage` · `calibration` · `theoretical_adequacy` · `counterevidence` ·
`human_control`

`theoretical_adequacy` is the one that cannot be automated: it asks whether Laclau/Mouffe categories are
applied to evidenced relations rather than asserted from names or source lists. `human_control` asks whether
the output keeps description, proposed reading and validated finding apart.

An item with no evidence references is marked **unscorable** rather than dropped: it cannot be assessed for
evidence accuracy, and removing it from the sample would silently raise the average.

## Ingest scores

```bash
python scripts/agent_review_worksheet.py ingest review/scores.csv \
    --manifest review/manifest.json --out review/record.json --reviewers 2
```

Validation is strict and returns problems instead of clamping: unknown `blind_id`, missing reviewer,
non-numeric or out-of-range score, an item scored by fewer reviewers than required. A worksheet with any
problem produces `"publishable": false`.

## Agreement arithmetic

Per dimension: percent agreement and Cohen's κ, for exactly two reviewers.

* **One reviewer is never agreement.** The function returns `reliable: false` with the reason rather than a
  κ of 1.0 — the most common way a review result gets inflated.
* **κ < 0.4** is reported as "rubric needs revision before reporting" rather than as a finding.
* A single-reviewer sample cannot be published, and the record says why in `caveats`.

## Record

`record.json` holds the manifest, every score with its reviewer and notes, the summary (means, agreement,
caveats), a deterministic `review_id` and `publishable`. It is the document a paper cites: the sample can
be regenerated from the corpus and the seed, and the scores can be re-ingested against the same manifest.

## Persist the record

```bash
python scripts/agent_review_worksheet.py ingest review/scores.csv \
    --manifest review/manifest.json --out review/record.json --reviewers 2 --save
```

`--save` writes through `ReviewRepository` to `ai26__agent_reviews` using
`LACLAUGPT_MONGODB_URI`/`LACLAUGPT_MONGODB_DATABASE`. The repository is idempotent on the deterministic
`review_id`: rerunning the same sample updates that record rather than creating a duplicate, and the
original `created_at` is preserved while a second reviewer's completed scores replace the body. The
collection is injected, so the module and tests import without MongoDB; the private connection is opened
only when the flag is used.

## Not implemented here

- Collecting the review *itself* — that is Tomi's judgement, and no script substitutes for it.
- Pulling items straight from the summaries store: `build` takes an export, so the review can be run on a
  laptop without database access.

