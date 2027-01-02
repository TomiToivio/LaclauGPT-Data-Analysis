# Stage 0: lightweight preprocessing and the relevance gate (issue #273)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](stage0/EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](stage0/EU_PARLIAMENTARY_ARENA.md).


Stage 0 runs after collection and before Stage 1 (multimodality). It does two things: it **enriches**
text with cheap, local, auditable signals, and it applies a **project-scoped relevance policy** that
can hold a record for review before an expensive stage touches it. It is not discourse analysis, and
it never rewrites the scientific steps.

```text
collected item ──▶ Stage 0 (enrichment + policy) ──▶ Stage 1, 2, …
                     │
                     └── stage_0 record: evidence, decision, policy version
```

## What is implemented here (bounded, deterministic, CPU-only)

| Surface | Implementation | Notes |
|---|---|---|
| Normalisation | `stage0/textnorm.py` | NFC, collapsed whitespace, a **separate** comparison copy; the original text is never modified |
| Structural features | `stage0/textnorm.py` | hashtags, mentions, URLs, length, `text_sha256`; duplicates are recorded, never collapsed |
| Language identification | `stage0/langid.py` | deterministic stopword-and-script profiles with inflection tolerance; returns `und` rather than guessing; optional Lingua/fastText second opinion whose disagreement is recorded |
| Entity mentions | `stage0/entities.py` | longest-alias-first matching against a researcher-approved registry; ambiguous homonyms stay unresolved; fuzzy matching only if RapidFuzz is installed and only as a candidate |
| Topics | `stage0/topics.py` | keyword rules from a versioned taxonomy, inflection-tolerant, with exclusions; the keywords that fired are recorded |
| Policy | `stage0/policy.py` | the six modes of the issue; hold-not-reject; manual override recorded |
| Record contract | `stage0/contract.py` | pydantic, `extra="forbid"`, one namespaced block with evidence, decision, policy and tool versions |
| Batch runner + CLI | `stage0/runner.py`, `scripts/run_stage0.py` | idempotent per `(source_id, input_sha256, policy_version)`; JSON list or JSONL in, JSONL out |

## Policy modes

`enrich_only` records the evidence and forwards everything — shadow mode, and the shipped default.
`topic_only`, `entity_only`, `topic_or_entity` and `topic_and_entity` gate; `manual_only` holds
everything for a human. In every gating mode a record that matches nothing is **held**, never
rejected, and its raw text stays where the collector put it.

Three rules are structural rather than stylistic:

- **A failure is never an exclusion.** Missing text, an unknown language or an ambiguous entity leaves
  the record pending and retryable. Defaulting to "not relevant" would shrink the corpus along whatever
  was flaky that hour.
- **Language eligibility is independent of relevance.** Both must pass in gating mode; an unknown
  language is recorded as `language_unknown` and, when the project does not allow unknown languages,
  holds the record even if a topic matched.
- **Every decision cites its rules.** `reason_codes` and `matched_rules` make a decision reproducible
  and re-evaluable when the policy version changes.

## Running it

```bash
python scripts/run_stage0.py --items items.json --config config/stage0/ai26.yaml --dry-run
python scripts/run_stage0.py --items items.json --config config/stage0/ai26.yaml --out stage0.jsonl
python scripts/run_stage0.py --items items.json --config config/stage0/ai26.yaml \
    --mode topic_or_entity --out stage0-gated.jsonl
```

`--dry-run` prints routing counts, reason codes and detected languages and writes nothing.

## Measured on 60 live AI26 records (2026-12-09)

```text
enrich_only     → approved 60, hold 0,   language_unknown 17, languages [en, und]
topic_or_entity → approved 4,  hold 56,  no_topic_match 56, no_entity_match 56
```

That gap **is the finding, and the reason the shipped configuration is `enrich_only`.** With five
topics and seven entities, a gating run would hold 93 % of a recent sample. The taxonomy and entity
registry are the research decisions the issue reserves for the researcher, and the thresholds belong
after the human-labelled audit, not before it.

## Deliberately not implemented in this change

The issue is an umbrella, and these are separate landings:

1. **`collected_urls` / `incoming_urls` collections** — the dedup registry, atomic promotion, the
   seven-day freshness window and the expiry job. Stage 0 here is a batch enricher; it does not own the
   queue.
2. **The private review UI** — list/filter holds, approve/reject with confirmation, edit approved
   lists, audit trail.
3. **The classifier comparison** — encoder, SetFit and the optional decision model against the
   keyword baseline on a labelled held-out split, with recall prioritised.
4. **Stage 1 dispatch enforcement** — "a held record never starts Stage 1" must be proven at the
   enqueue and at the worker, which belongs with the queue work above.

Each is a bounded issue of its own; none of them changes Stage 1/2 methodology.

## Editing note

This document is edited collaboratively by the collective intelligence: an assemblage of Tomi Toivio
(tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
