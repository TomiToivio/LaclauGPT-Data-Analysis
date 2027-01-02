# A runnable walkthrough of the analysis pipeline

This directory is the smallest complete run of the pipeline: **invented records in, the real phases out**,
with no model, no database and no credential. It is a companion to
[`docs/DATA_ANALYSIS_PIPELINE.md`](../../docs/DATA_ANALYSIS_PIPELINE.md) and
[`docs/ACTIVE_PIPELINE_WALKTHROUGH.md`](../../docs/ACTIVE_PIPELINE_WALKTHROUGH.md): those explain the stages
in prose, this one executes them.

## Run it

```console
$ python examples/synthetic_walkthrough/run_walkthrough.py --workdir /tmp/ai26-walkthrough
workdir: /tmp/ai26-walkthrough
phases: phase_1, phase_2, phase_3.dna
records reaching an analysis: 2/2
artefacts: phase_1.sqlite3, phase_2.sqlite3, phase_3/dna.json
empty corpus: documents=0 failures=[]
```

Expected exit status is `0`. The script also asserts its own expectations, so a change in control flow
fails the walkthrough instead of quietly printing a different story.

## What to look at afterwards

| Artefact | What it holds |
| --- | --- |
| `phase_1.sqlite3` | one row per source and step: `preprocess`, `multimodal_analysis`, `video_analysis`, `social_semiotics`, `postprocess`, each with status, output and error |
| `phase_2.sqlite3` | the Laclau/Mouffe analysis step, reading the phase-1 description |
| `phase_3/dna.json` | the optional discourse-network projection over the declared signifiers |

Open the SQLite files with any viewer (`sqlitebrowser`, `sqlite3`, Python's `sqlite3`) and follow one
`source_id` down the `step_results` table.

## What is stubbed, and why

`STUB_ANALYSIS` is a fixed paragraph returned for every prompt. `analysis.run` takes `analyze` as an
argument and never imports a provider, so the walkthrough exercises the pipeline's own logic — step order,
prerequisites, skipping, storage, failure reporting — without a model. A real deployment passes its
OpenAI-compatible callable in the same place.

Nothing here is corpus content. The records are invented, the vocabulary (`signifiers`, `actors`) is
declared inline, and the outputs are not research results.
