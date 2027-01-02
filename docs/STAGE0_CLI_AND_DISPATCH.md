# Stage 0 extensions: policy file, CLI and dispatch preflight (#841)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](stage0/EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](stage0/EU_PARLIAMENTARY_ARENA.md).


Stage 0 itself is documented in `stage0/` and the parent specification (#273). This note covers the
three things added for #841 — a versioned policy file, a command line, and the checks that must pass
before a record may start Stage 1 — plus the optional adapters and what they may not do.

## A policy is a file

`python -m laclaugpt_data_analysis.stage0 --print-config` prints the resolved policy. The shape is
`config/stage0/ai26.stage0.example.yaml`, which is a reviewed example, not the active deployment:
the live policy belongs in `LaclauGPT-Private`.

`load_config()` refuses an unknown key. A typo in a policy is a silent change in what the gate does,
so it is an error rather than a default. Every `stage_0` block records `policy_version`, which is
what makes re-evaluation after an edit visible instead of retroactive.

## The CLI

```bash
python -m laclaugpt_data_analysis.stage0 \
  --input records.jsonl \
  --config config/stage0/ai26.stage0.example.yaml \
  --out stage0.jsonl --summary
```

- Input: one JSON object per line, with `source_id` and `text` (or `content`).
- Output: the record plus a `stage_0` block — evidence, routing, reason codes, policy version.
- `--summary` prints routing and language counts to stderr; `--print-config` prints the policy and
  exits without reading input.
- No network, no model, no database. The deterministic baseline *is* the command.

## Dispatch preflight

`check_dispatch()` answers one question: may this record start Stage 1 **now**? It is separate from
the relevance decision on purpose, because:

| Check | Rule |
| --- | --- |
| Freshness | published no more than 168 h before dispatch (boundary inclusive); older records may not start |
| Unknown/future dates | `publication_time_unknown` and `published_in_future` — a metadata problem, not freshness |
| Approval | requires an explicit approval or a recorded manual approval; a Stage 0 hold does not count as one |
| Security | a blocked or restricted record never starts, approval notwithstanding |
| Idempotency | a record with `stage1_started_at` or `processed_at` is not dispatched twice |

A manual approval overrides a relevance hold and **cannot** bypass the age cutoff or a security
block. That is the whole reason these checks are not folded into `decide()`: a policy edit must not
be able to unlock an old or restricted record.

## Optional adapters

- `enrich_with_spacy()` adds NER spans and lemmas when spaCy *and* a model for the detected language
  are installed and configured (`model_for={"fi": "fi_core_news_sm"}`). If either is missing it
  returns `available: False` with a note and the run continues on the baseline. A broken model never
  fails a batch.
- `TopicClassifier` is the seam for an encoder, SetFit or LLM classifier; `NullClassifier` is the
  explicit baseline. An adapter adds evidence; it may not turn a hold into an approval on its own.

## What is not here, deliberately

- No activation. Shadow evaluation and researcher validation come first; nothing in this module
  changes a running pipeline, and the legacy `relevance_gate.py` pilot is untouched.
- No deletion, no rejection-on-uncertainty, no translation.
- No language lists for AI26 hard-coded: the language rule belongs to the private policy.
