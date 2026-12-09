# Critical AI Studies: evidence-linked critical coding of AI discourse

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. The
codebook is a sensitising draft; no validation study has been run.

This is the principal optional AI26 strategy: it applies the critical AI studies repertoire to records
the core pipeline has already analysed, without becoming a mandatory core step and without changing
any core output.

## Theory and research questions

The strategy treats AI discourse as a site where political economy, ideology and infrastructure are
articulated together, and asks:

1. **Which conception of AI is assumed?** Acceleration, safety/control, or contestation — and what does
   that framing make difficult to say?
2. **Who gains and who bears cost or risk?** Productivity and competitiveness claims are frequent;
   named costs and named bearers are the interesting cases.
3. **What work is assumed?** Labour is often absent from AI discourse precisely where it is
   constitutive (annotation, moderation, extraction).
4. **Which infrastructure is taken as given?** Compute, energy, connectivity and ownership.
5. **What governance arrangement is treated as settled?** Regulation as obstacle or as condition;
   sovereignty claims.

The approach follows the critical AI studies agenda associated with Simon Lindgren and the wider
sociology of AI: attention to power, labour, data and infrastructure rather than only to capability
claims. It is deliberately compatible with the Laclauian core: the core reads articulation and
frontier; this strategy reads what the articulation assumes.

## References

- Simon Lindgren, *Critical AI Studies* (research programme; AI26 agenda) — framing of the critical
  questions, not a coding scheme.
- Kate Crawford, *Atlas of AI* (2021) — infrastructure, labour and data as the material politics of AI.
- The AI26 project plan (Tomi Toivio) — Finnish arena, formations, and the study's own definitions,
  which take precedence over this README.
- The repository's own AI26 semantics note (`AGENTS.md`, `skills/laclaugpt-data-analysis/SKILL.md`):
  formation labels are provisional sensitising categories, not actor identities.

No citation above is claimed to validate this codebook. Where the literature and the corpus disagree,
the corpus evidence wins and the disagreement is a finding.

## What it reads, and what it may quote

Completed core results for one project (`core_statuses`, default `["analyzed"]`). From each record:
`content.title`, `content.text`, and `core.analysis.summary`.

The summary is the core pipeline's reading, not the source's words. It may be cited only under the
stage name `core.analysis.summary`, and a quotation that does not occur verbatim in the named section
rejects the record.

## Output schema

Envelope `strategy-result/1` plus:

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "codings": [{
    "dimension": "political_economy",
    "label": "productivity_and_growth_claim",
    "description": "…",
    "evidence_ids": ["e1"],
    "confidence": 0.4,
    "uncertainty": "…"
  }],
  "silences": ["no account of who performs the annotation work"],
  "positioned_actors": ["…"],
  "summary": "…"
}
```

`silences` is not a defect list. In this literature a silence about labour or infrastructure is a
finding, and it is recorded with the same seriousness as a coding.

## Settings and codebook

`settings.example.json` is disabled and uses the repository's NooPunk/AI26 provider naming
(`qwen_cloud`, `qwen3.8-flash`). Laskin deployments switch `provider.kind` to `ollama_local`; the
provider difference between hosts is intended, not drift.

`codebook.json` declares six dimensions and fourteen provisional labels, plus explicit coding rules.
It is marked *sensitising draft*: labels are handles for reading, not categories a record belongs to.

## Model and tools

- Provider: `ollama_local`, `ollama_cloud` or `qwen_cloud` (existing adapters; no automatic cloud
  fallback).
- Tools: optional read-only graph retrieval, off by default. When enabled it is advisory: retrieved
  passages may not be quoted unless the quotation also occurs in the record shown above.
- Prompt: `strategy.critical_ai_studies.v1`, hashed into every result.

## Storage

MongoDB, collection `<project>__strategy_results`, unique index on
`(project_id, strategy, idempotency_key)`. The SQLite backend mirrors the same semantics for local
work; CSV export is a view, not a schema. Nothing is written to the core collections.

## Execution

```bash
python analytical_strategies/critical_ai_studies/critical_ai_studies.py \
    --settings <private settings.json> --check
python analytical_strategies/critical_ai_studies/critical_ai_studies.py \
    --settings <private settings.json> --dry-run
python analytical_strategies/critical_ai_studies/critical_ai_studies.py \
    --settings <private settings.json> --limit 20 --report out/critical-ai-2026-12-09.json
```

A run is bounded (`batch_size`, `scan_limit`), retries only transient provider failures
(`max_attempts`), and isolates one record's failure from the batch.

## Limitations

- **No validation.** The codebook has not been tested against human coding, and inter-coder agreement
  is unknown.
- **One model, one reading.** A single structured call per record; no ensemble, no second coder.
- **The model's confidence is uncalibrated** and is stored as a self-report, never as evidence.
- **Language.** The prompt is English; Finnish material is coded in English with Finnish quotations,
  which may lose connotation.
- **Absence is hard.** `silences` depends on the model noticing what is not said; treat it as a
  checklist for human reading, not as a measured absence.

## Human validation

Every row is `PROVISIONAL`. Validation means: read the quoted span, decide whether the coding follows,
and record `ACCEPTED`, `REJECTED` or `REVISED` with a note. A coding that cannot be traced to its
quotation must be rejected even when it reads plausibly — that is the whole point of the evidence rule.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
