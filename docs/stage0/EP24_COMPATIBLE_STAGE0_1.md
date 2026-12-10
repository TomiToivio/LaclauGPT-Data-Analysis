# EP24-compatible Stage 0–1 contract — proposal for review (#866)

**Status: review-only. Not activated.** Nothing in the live pipeline imports `ep24_compat`, no prompt in this
contract is wired to a stage, and no collection has been written. The module is inert until someone reviews and
wires it.

Owner directive: `TomiToivio/LaclauGPT#228`. This document extends the merged `#859` contract rather than
replacing it: `Stage0Envelope` here is an *enrichment* envelope, produced alongside the existing `Stage0Result`,
and `Stage1Reconciled` points back at Stage 0 by `input_sha256`.

Artefacts:

| path | what |
| --- | --- |
| `src/laclaugpt_data_analysis/ep24_compat/contract.py` | the models and their validators |
| `schemas/ep24_compatible_stage0_1.v1.schema.json` | JSON Schema, draft 2020-12, generated from the models |
| `prompts/ai26/ep24_compat_typed_extraction_v1.md` | drafted extraction prompt, `STATUS: INACTIVE DRAFT` |
| `prompts/ai26/ep24_compat_targeted_sentiment_v1.md` | drafted sentiment prompt, `STATUS: INACTIVE DRAFT` |
| `tests/test_issue866_ep24_compat_contract.py` | 18 tests, one per rule the contract must not lose |

## Scope: two stages, two different jobs

**Stage 0** decides *what is mentioned* and *what is said about a target*, with evidence and offsets. It runs on a
single text, it is cheap, and it is allowed to abstain.

**Stage 1** reconciles those immutable mentions against the whole record — transcript, image alt text, video
description, publisher metadata. It does not edit Stage 0; it produces a separate `Stage1Reconciled` that names
the Stage 0 row it looked at and what happened to it (`unchanged`, `corroborated`, `contradicted`, `extended`).

Keeping them apart is the point. A Stage 1 that rewrites Stage 0 destroys the difference between "the text said
this" and "the record agrees", and that difference is the finding.

## The rules, and why each exists

### Language policy is per study, not global

AI26 is English/Finnish: a record in another language is outside that study's frame. EP24 is multilingual by
design, and applying an AI26 language gate to it would silently delete most of the corpus. So
`LANGUAGE_POLICY = {"ai26": {en, fi}, "ep24": None}` is a validator, not a convention.

A language with no local model is **recorded**, not dropped: `model_unavailable: true` plus the model name. EP24
material must never go to an external API, so "no model" is a provenance fact to be reported, not a reason to
lose the record.

### Privacy is a default

An unidentified person is anonymous: no `canonical_id`, no `display_name`, no `identity_basis`. Identity exists
only from an approved roster or a corroborated public role through an authorised registry. The validator enforces
this structurally, because the alternative — remembering to blank the name — fails exactly when someone is
tired.

Two things this deliberately does **not** do: it does not claim the anonymous speaker is grassroots (that is an
arena inference, not an identity fact), and it does not geocode anything (spatial/temporal strategies `#843`/`#846`
own that).

### Candidates are never blended

A fuzzy match is `candidates: [{canonical_id, score, method}]` plus a `resolution` of `resolved`, `ambiguous` or
`abstained`. Collapsing to one id would delete the disagreement that is itself the measurement — the same rule
`#833` applied to named-entity producers.

### Abstention is a value

A sentiment record either carries a polarity with a quote, or sets `abstained: true` with a reason and stays at
zero. "No opinion expressed" and "a neutral opinion" are different claims and must not share a representation.
The same holds for topics: `status: not_matched` is a recorded outcome, not an absent record.

### Evidence points at the text

Every mention, topic match and non-neutral sentiment carries an `evidence_quote` that must be an exact substring
plus an offset span. This is what makes `#769`'s 18.4 % unlocatable-quote finding measurable in the new contract
rather than hidden by it.

### A date is never invented

`EventReference.date` requires a `date_basis` of `explicit_text` or `publisher_metadata`. A date with
`date_basis: "unknown"` is rejected by the validator, which is the cheapest possible place to enforce it.

### No new ontology

Types and signifiers are plain strings from supplied registries. The test suite greps the module for `rdflib`,
`owlready2`, `skos:`, `schema.org` and `prov:` — none may appear. Adding a vocabulary is a separate decision with
its own review, and it is not smuggled in through an enrichment contract.

## What is explicitly out of scope here

- **No AI26 relevance filtering in the EP24 path.** It is not a gate in this contract, and the prompt says so.
- **No theoretical role for topics.** ManifestoBERTa and similar are comparison instruments
  (`comparison_only: true`), never the category system.
- **No geocoding, no dates from inference, no arena inference from anonymity.**
- **No live activation.** A reviewer decides whether Stage 0 wires `ep24_compat` at all; the test suite asserts
  that `stage0/` does not import it today.

## What a reviewer has to decide

1. **Type registry.** Which type ids are approved for EP24, and who maintains them? The contract takes strings;
   it does not decide the vocabulary.
2. **Roster.** Which registry is authorised for person identity, and what is the corroboration standard for
   "public role"?
3. **Reconciliation policy.** When Stage 1 contradicts Stage 0 — the transcript says one thing, the caption
   another — does the record carry both, or does one win? The contract can express both; the policy is not mine
   to set.
4. **Sentiment baseline.** Is NewsSentiment agreement reported as a validation statistic, or used to choose
   between instruments?

Until those four are answered, Stage 0 enrichment stays review-only.

LaclauGPT
