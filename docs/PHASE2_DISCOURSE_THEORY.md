# Phase 2: discourse theory as a pipeline step (#802)

Phase 2 is Laclauian discourse analysis with the parts a pipeline needs and the theory does not
supply: a normalised entity layer, a stored document with provenance, idempotent persistence, and
an optional read-only graph context.

**The scientific core is not here.** `discourse_theory/step_1_discourse_theory.py` is TOMI-LOCKED
and stays exactly as it is: its models, its system prompt, its referential-integrity validator.
This package imports that module read-only — it does not copy it, so there is no second prompt to
drift. The theory is Laclau & Mouffe (2001 [1985]) ch. 3 and Laclau (2005) chs. 4–6, as encoded
there.

## The two steps

| Step | Module | What it does |
| --- | --- | --- |
| **Analysis** | `discourse_theory/step_1_discourse_theory.py` (locked) | One model call: evidence envelope → `DiscourseAnalysis`. Strict JSON, zero temperature, validator on every result. |
| **Structured output** | `phase2/structured_output.py` | Normalise entities → remap the graph → **re-validate against the locked validator** → envelope with identity and provenance. |

The order is the point. Normalisation runs *before* validation, so a merge that would break the
theory's own rules — for example two "demands" that collapse into one and can no longer support a
populist reading — fails loudly instead of being stored.

## The stored document

One interpretation is one document in `phase2__analyses`:

- `analysis_id` — sha256 of `project_id`, `source_id`, `prompt_version`, `model`. The identity of
  a reading, not of a source.
- `schema_version`, `created_at`, `prompt_version`, `model`, `project_id`, `collection_id`.
- `analysis` — the validated `DiscourseAnalysis` payload.
- `provenance` — evidence count, sha256 of the evidence envelope, number of entities merged, graph
  context rows used.
- `normalization` — `key_version` and the explicit merge record (`into`, `from`, `kind`, `label`).
- `graph_context` — rows supplied to the prompt, if any.

Re-running the same interpretation replaces the same document and keeps its first `created_at`.
Changing the model or the prompt version creates a **new** document beside the old one: a different
model's reading is a different reading, and overwriting it would hide the disagreement.

The JSON Schema is generated from the locked model — `phase2/schemas/phase2_discourse_theory.schema.json`
— so the stored shape cannot drift from the theory's own types.

## Entity normalisation (#802 requirement)

`phase2/normalization.py`:

- label normalisation: Unicode NFKC, case folding, whitespace collapse, leading/trailing punctuation;
- merge **only** when the normalised label is identical **within the same node kind**;
- **never** similarity, stemming or embeddings. Finnish compounding turns fuzzy matching into a
  generator of false identities, and a false identity is a corrupted claim;
- every merge is recorded, and evidence IDs are unioned rather than dropped;
- relations that a merge turns into self-loops are removed, because they carried no relational
  claim to begin with.

Diacritics are preserved: `tekoäly` and `tekoaly` are different strings, and a normaliser that
folds them is doing harm in Finnish.

## Optional graph-RAG context

`phase2/graph_context.py` can attach a bounded, read-only view of what the project graph already
knows about the entities a document mentions (via `falkordb_graph.FalkorDBClient`):

- disabled unless FalkorDB is explicitly enabled; no query is attempted otherwise;
- read-only (`ensure_read_only`) and row-capped;
- returned rows are **context**, never `evidence`: the locked validator only accepts evidence IDs
  the input supplied, so graph material can inform a reading but cannot be cited as source text.

## Running it

```bash
# analysis + structured output, printed, nothing written
python -m phase2.run --evidence evidence.json --model qwen3:32b \
  --project-id ai26 --collection-id ai26 --dry-run

# structured output from an existing reading, saved
python -m phase2.run --evidence evidence.json --result analysis.json --model qwen3:32b \
  --project-id ai26 --collection-id ai26 --save

# with graph context
python -m phase2.run --evidence evidence.json --result analysis.json --model qwen3:32b \
  --project-id ai26 --collection-id ai26 --graph-context --dry-run
```

`--save` needs `LACLAUGPT_MONGODB_URI`; `--dry-run` needs nothing but the two JSON files, which is
what makes the structural step testable without a model.

## What this does not do

- It does not change the locked prompt, models, or validator, and it does not register itself in
  the active pipeline; wiring Phase 2 into orchestration is a separate, reviewed decision.
- It does not translate, stem or fuzzy-match entity labels.
- It does not render: a Phase 2 view in the dashboard is a Visualization task.
- The prompt is v1 of a working implementation, not a validated instrument. It will be improved,
  and `prompt_version` exists so that improvement is visible rather than silent.
