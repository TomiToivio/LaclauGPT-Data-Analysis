# One AI26 record through the analysis

This walkthrough follows a single record from the moment it is read out of MongoDB to the analysis a researcher
can quote. Every step names the file that does the work and the function to open, so the method can be checked
rather than taken on trust.

The five steps are the ones in [the README map](../README.md#the-analysis-in-five-steps), in the order
`run_canonical_pipeline` runs them. The seven `laclaugpt/step_0*.py` files are **not** in this path: they are
Tomi's hand-coding stubs and raise `NotImplementedError` where a human-written analysis belongs.

## The record

A canonical AI26 record (`src/laclaugpt_data_analysis/canonical.py`) is one document with a fixed shape:

| section | what it holds | why it matters |
| --- | --- | --- |
| `source_url` | the canonical identity of the document | every later claim cites this, not a title |
| `source` | platform, author, publication time, arena, language, `raw_metadata` | lets a reader see who said it, when, and in which arena |
| `content.text` | the original-language text | the evidence; a translation never replaces it |
| `analysis` | proposals produced by the model, each with evidence ids | what the pipeline asserts, not what it assumed |
| `provenance` | one entry per processing act | shows which model, prompt and date produced the analysis |

## Before step 1, if it is switched on: the relevance gate

`src/laclaugpt_data_analysis/relevance_gate.py`, wired into the worker by
`src/laclaugpt_data_analysis/distributed_worker/handler.py`.

Off by default. When enabled it decides whether a collected item contains enough AI discourse to be worth the
model passes at all. It is a gate, not an analysis: a record it refuses is not analysed, and the refusal is
recorded rather than silently dropped.

## Step 2 — preprocess

`src/laclaugpt_data_analysis/stages/preprocess.py`, function `preprocess_record`.

Cleans the record before any model sees it: normalises whitespace, records the language, and — for media records
— extracts what later stages need. Nothing here interprets the text; a stage that did would make its errors
invisible inside the analysis.

## Step 2b — frame / visual, only when media is present

`src/laclaugpt_data_analysis/stages/frame.py` and `src/laclaugpt_data_analysis/stages/ai26_visual.py`.

AI26 is text-only by default, so most records never reach these files. When a record does carry media, `frame.py`
describes still images and video frames and `ai26_visual.py` holds the AI26-specific visual prompt. Keeping them
separate means the text path has no media dependency at all.

## Step 3b — whole-video evidence, only when the record carries video

`src/laclaugpt_data_analysis/stages/video.py`, function `analyze_video`.

AI26 collects text. A record with video is the exception, and this module is what makes the exception
inspectable: it decodes the file locally, samples ordered frames at intervals, and asks the model about
the sequence rather than about a single still. Records without video are recorded as `not_applicable` and
are never blocked by this stage — the default path does not depend on a media toolchain being installed.

## Step 3 — summary

`src/laclaugpt_data_analysis/stages/summary.py`, function `summarize_record`.

One descriptive pass over the whole document. The prompt asks for description, not evaluation, because this output
becomes context for the discourse analysis and an evaluative summary would pre-empt it.

## Step 4 — Laclau

`src/laclaugpt_data_analysis/stages/laclau.py`, function `discourse_analysis`.

The Laclau/Mouffe reading: articulation, the construction of an "us" and a "them", the frontier between them,
nodal points, floating and tendentially empty signifiers, demands and affects. Each element must arrive with the
evidence it rests on; an element without evidence is a proposal a reviewer can reject, and the prompt says so.

## Step 5 — postprocess

`src/laclaugpt_data_analysis/stages/postprocess.py`, function `postprocess_record`.

Turns the model's proposals into the canonical `analysis` record: it resolves evidence ids against the stored
record, drops proposals whose evidence does not resolve, and writes the uncertainty that survives. This is where a
plausible sentence becomes a citable finding — or does not.

## Step 5b — evidence integrity

`src/laclaugpt_data_analysis/stages/evidence.py`, functions `locate_quote` and `evidence_ids`.

This is the pipeline's central rule, and it is deliberately one small file: **a model-proposed quotation
counts as evidence only when the code can point at it in the source text.** `locate_quote` searches the
stored text (including elided quotations joined with an ellipsis) and returns real character offsets when
it finds the words.

When it does not find them, the evidence is kept with `exact=False` rather than deleted. That is a
methodological choice: silently dropping non-verbatim quotes would hide the rate at which the model
paraphrases instead of quoting, and that rate is itself a finding about the model's reliability. A
reviewer can therefore see both what was verified and what was not.

## Step 6 — the evidence graph

`src/laclaugpt_data_analysis/stages/graph.py`, function `build_discourse_graph`.

Projects the analysis into the portable graph the network views read: nodes for actors and concepts, edges only
where a statement with evidence connects them. Co-mention or shared party is not an edge; the graph module says so
in its own docstring, and the export refuses to invent one.

## What comes back out

The record is written with its `analysis` and `provenance` intact. A researcher opening it sees, for each claim:

1. the exact text it was drawn from (`content.text`), in the original language;
2. which stage and model produced the claim (`provenance`);
3. which evidence ids back it, and whether they resolved.

If any of those three is missing, the claim is not evidence — it is a proposal, and the record says which is
which.

## Checking the map instead of trusting it

```bash
python tools/steps_map.py --check     # fails when the README map and the code disagree
python -m pytest tests/test_issue_636_readme_map.py
```

The map is generated from the modules themselves, so a renamed stage breaks the check rather than leaving a
comfortable lie in the README.
