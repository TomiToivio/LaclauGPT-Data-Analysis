# One record through the active pipeline

This walkthrough follows a single synthetic AI26 text record through the code a researcher should
read. The numbers and text are illustrative; the control flow is the one `run_canonical_pipeline()`
actually uses.

The record arrives from Collection as a `CanonicalRecord` with a `source_url`, source metadata,
`content.text` and a `handoff` status. The runner never replaces that raw record; it adds derived
analysis fields and stage records.

```text
CanonicalRecord
  -> preprocess
  -> modality routing / optional visual analysis
  -> summary
  -> Laclau discourse analysis
  -> postprocess
  -> discourse graph
```

## Step by step

| Step | What changes in this record | Read this file |
| --- | --- | --- |
| 1. preprocess | Adds derived representations only: transcript, OCR, frames or translations when the record has media. It never interprets the text. | [`stages/preprocess.py`](../src/laclaugpt_data_analysis/stages/preprocess.py) |
| 2. modality routing | Records what can be analysed. A text-only post takes the text path; a usable image or video frame can take the visual path. AI26 visual analysis is opt-in and text-only is the default. | `stages/runner.py`, [`stages/frame.py`](../src/laclaugpt_data_analysis/stages/frame.py), [`stages/ai26_visual.py`](../src/laclaugpt_data_analysis/stages/ai26_visual.py) |
| 3. summary | Writes the descriptive first pass: what the post says, entities, topics, claims, demands and imagined futures. The description is deliberately not the theory. | [`stages/summary.py`](../src/laclaugpt_data_analysis/stages/summary.py) |
| 4. Laclau analysis | Proposes articulation: nodal points, floating/empty signifier candidates, formations, collective subjects, frontiers and affects, with evidence references. | [`stages/laclau.py`](../src/laclaugpt_data_analysis/stages/laclau.py) |
| 5. postprocess | Validates the proposals and writes the canonical `analysis` fields. Every object is `PROVISIONAL`; corpus-level claims carry `corpus_validation_required`. | [`stages/postprocess.py`](../src/laclaugpt_data_analysis/stages/postprocess.py) |
| 6. graph | Projects the record's coded relations into the discourse graph used by export and the dashboard. | [`stages/graph.py`](../src/laclaugpt_data_analysis/stages/graph.py) |

The optional Step 0 relevance gate runs **before** this sequence when an operator has enabled it.
It writes a `relevance` block and a handoff decision; it is off by default. See
[`relevance_gate.py`](../src/laclaugpt_data_analysis/relevance_gate.py) and
[`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md). It is not part of the default
runner below.

## What shapes the interpretation

Three code-level decisions decide which model proposals reach the canonical record. They are
recorded here because changing any of them changes what the instrument measures; treat a change
as a methodological decision, not as cleanup.

| Decision | Default | What it does | Where |
| --- | --- | --- | --- |
| Step 0 relevance gate | off | Classifies whether a record contains AI discourse before the pipeline and writes a handoff decision. The review line (confidence 0.60) flags uncertain items for a human but never changes the label. Text longer than the 9,000-character state cap is classified chunk by chunk (4,000-character chunks) so truncation cannot decide the label. | [`relevance_gate.py`](../src/laclaugpt_data_analysis/relevance_gate.py), [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) |
| Evidence verification | on | A quotation is evidence only when it occurs in the retained source text after whitespace/case normalisation; offsets stay in the original text. Quotes shorter than 12 characters are refused as exact evidence. A quote that cannot be located is kept with `exact=False` and no offsets rather than dropped, so paraphrase rates stay visible. A located match is mechanical only: it does not establish who said the words, whether the surrounding text endorses or reports them, or what they signify politically. | [`stages/evidence.py`](../src/laclaugpt_data_analysis/stages/evidence.py), `_MIN_QUOTE_CHARS = 12` in [`stages/proposals.py`](../src/laclaugpt_data_analysis/stages/proposals.py) |
| Evidence gate | off (env `LACLAUGPT_AI26_REQUIRE_EVIDENCE`) | Drops the coded object fields in `CODED_OBJECT_FIELDS` (formations, signifiers, nodal points, floating signifiers, empty-signifier candidates, imaginaries, us, them) and relation fields (antagonisms, equivalence chains, difference chains) whose evidence ids never resolve to `exact=True`. `demands` and the summary projections are not covered by this gate. Dropped labels are recorded in `analysis.uncertainty` and the failed evidence is kept. | [`evidence_gate.py`](../src/laclaugpt_data_analysis/evidence_gate.py) — decision D4 in [`AI26_OPEN_DECISIONS.md`](AI26_OPEN_DECISIONS.md) |

Two further boundaries matter when reading results:

- Graph membership is not validation: the graph emits `EVIDENCE_IN` links for every evidence record, including `exact=False` quotations; read the evidence record's `exact` flag or run the evidence gate.
- The source-evidence abstention (`analysis.status = "no_evidence"`) is mechanical: when a record
  has no materialised text, transcript, OCR or frame description, the pipeline records an
  abstention instead of interpreting metadata as source evidence
  ([`stages/evidence_gate.py`](../src/laclaugpt_data_analysis/stages/evidence_gate.py)).
- Optional Phase 3 methods are opt-in; a failure is written to `analysis.plugin_failures` and
  cannot block the Phase 0–2 record ([`stages/optional.py`](../src/laclaugpt_data_analysis/stages/optional.py)).
  Every coded object stays `PROVISIONAL`; corpus-level claims carry
  `corpus_validation_required` ([`stages/postprocess.py`](../src/laclaugpt_data_analysis/stages/postprocess.py)).

## What the researcher can inspect afterwards

- the original `source_url` and `content.text` are unchanged;
- `human_readable.summary` contains the descriptive pass;
- `analysis` contains each coded object with evidence ids and `review_status`;
- `analysis.stages` (and the model-run records) show which stage produced what, with prompt and
  model provenance;
- `build_discourse_graph()` can be read without rerunning a model.

If the record has no readable source evidence, the runner records `pipeline_abstained` and stops
before asking for a summary or interpretation. An empty analysis is a legitimate finding, not a
reason to invent one.

## Where the code is allowed to change

- Scientific stage behaviour lives in the files in the table; changes there can change results and
  require tests and researcher review.
- Shared plumbing is in `stages/shared.py`, `stages/evidence.py` and the provider modules.
- `laclaugpt/step_*.py` is Tomi's human-owned scaffold and compatibility surface; it is not this
  runtime. Do not edit it as part of readability work.

This is the shortest path from the README map to the scientific logic. The fuller stage
descriptions remain in [DATA_ANALYSIS_PIPELINE.md](DATA_ANALYSIS_PIPELINE.md).
