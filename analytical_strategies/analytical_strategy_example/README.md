# Reference strategy: the pattern every optional strategy follows

**Status:** executable boilerplate, **disabled by default** like every strategy. It runs, it round-trips
through storage, and it is covered by `tests/test_analytical_strategies.py` and
`tests/test_analytical_strategy_packages.py`. It makes no scientific claim about any corpus and its
codebook is a placeholder.

Copy this directory, rename it, and replace the prompt, the output model and the codebook. Everything
else — project scope, evidence checking, provenance, idempotency, failure isolation, storage — is
already implemented once in `src/laclaugpt_data_analysis/strategies/` and must not be reimplemented
per strategy.

## Theory and research questions

None. This strategy exists to show the *contract*, not a method. Its only "question" — how does a
communication draw a distinction and which side does it indicate — is borrowed from
Niels Åkerstrøm Andersen, *Discursive Analytical Strategies* (2003), purely as a familiar example of
a coded field, and is not an operationalisation of anything in this directory.

## References

- Niels Åkerstrøm Andersen, *Discursive Analytical Strategies* (2003) — the origin of the
  distinction/indicated-side vocabulary used as an example of a coded field.
- This repository's `src/laclaugpt_data_analysis/strategies/` modules, which are the actual contract
  this file demonstrates.

## What it reads

Completed core results for one project (`core_statuses`, default `["analyzed"]`), and from each record
only two things:

| Input section | Where it comes from |
| --- | --- |
| `content.title`, `content.text` | the canonical record's own text |
| `core.analysis.summary` | the core analysis summary, labelled as the core's reading, not the source's words |

Nothing else is shown to the model, and nothing else may be quoted.

## Output

The shared envelope (`strategy-result/1`) plus this strategy's typed fields:

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "<canonical id>", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "distinction": "…",
  "indicated_side": "…",
  "inferred_opposite": "…",
  "confidence": 0.5,
  "uncertainty": "…"
}
```

`evidence` and `limitations` come from the shared base. A quotation that is not a verbatim span of the
named section rejects the record: the failure is stored as its own row and the batch continues.

## Settings and codebook

`settings.example.json` ships **disabled**. Copy it to a private path, set `enabled: true`, and name
the project; a run without `project_id` is refused, because an unscoped run would read every project's
corpus.

`codebook.json` is a placeholder. A real strategy replaces it and marks explicitly what is provisional.

## Model, tools, storage

Provider, tools and storage are configured in the same file: `ollama_local` / `ollama_cloud` /
`qwen_cloud` for a model, an optional read-only graph retrieval tool (off by default), and MongoDB
(canonical) or SQLite (local). See the directory README of any real strategy for what those mean in
practice.

## Execution

```bash
# rehearsal: reads, reports, writes nothing, calls no model
python analytical_strategies/analytical_strategy_example/analytical_strategy_example.py \
    --settings <your settings.json> --dry-run

# preflight: resolved configuration and usability
python analytical_strategies/analytical_strategy_example/analytical_strategy_example.py \
    --settings <your settings.json> --check

# local profile over a synthetic export, then CSV
python analytical_strategies/analytical_strategy_example/analytical_strategy_example.py \
    --settings <your settings.json> --records-jsonl records.jsonl --csv out/example.csv
```

## Limitations

- It is a template. Nothing it produces is a finding.
- The output model is minimal on purpose: a real strategy adds typed fields, not free prose.
- Confidence is a model self-report and is stored as such.

## Human validation

Every stored row is `PROVISIONAL` with `review.status = "PROVISIONAL"`. A researcher accepts, rejects
or revises it; the pipeline never does. A run that produced no quotable evidence produced no finding.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
