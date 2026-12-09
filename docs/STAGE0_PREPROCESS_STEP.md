# The Stage 0 preprocessing step: language → entities → signifiers (#841)

`preprocessing/step_0_preprocess.py` is the concrete first pass over collected records. It answers
one question per record — *does this post use one of the study's signifiers?* — and it never deletes
anything while doing so.

```bash
python -m preprocessing \
  --input records.jsonl \
  --signifiers ../LaclauGPT/codebooks/ai26/ai26.v3.yaml \
  --model gemma4:e2b \
  --out stage0.jsonl --summary
```

## The four steps

1. **Language.** The text, or the post's description when the text is empty, goes through the
   deterministic stopword-profile detector in `stage0/langid.py`. Only **English and Finnish** are
   processed. A confidently identified other language is dropped (`language_not_allowed`); a text
   whose language the detector cannot establish is **held** (`language_unknown`), because dropping it
   would remove posts for being short rather than for being foreign. Swahili is deliberately absent:
   there is no reviewed signifier list for it, and a language filter without keywords would guess.
2. **Entities.** When the language passes, spaCy NER runs for that language, and the surfaces are
   normalized (whitespace collapsed, surrounding punctuation stripped, case-folded, de-duplicated,
   sorted). They are **recorded, not used**: no filtering on entities yet. Without spaCy the list is
   empty and the reason is written into `tool_versions`.
3. **Signifiers.** The local model (`gemma4:e2b` by default) receives the study's signifier list read
   from the shared codebook — the same ids Collection searches with — and the post, and returns which
   signifiers actually appear, with short evidence quotes.
4. **Decision.** At least one signifier → `approved`. None → `drop` with `no_signifier_match`. Model
   unreachable, invalid JSON, or a signifier id that is not in the list → **`hold`**, never a drop.

## Why the failures hold

A timeout is not evidence that a post is irrelevant. Dropping on a model failure would shrink the
corpus along whatever happened to be flaky that hour, and the loss would be invisible in the
archive. `hold` keeps the record, its reason code and its model identity, so it can be re-run.

## Signifiers are not written in this module

`load_signifiers()` reads `kind: sign` entries from the shared codebook and takes every
`symbols`/`icons`/`indices` surface for English and Finnish — 36 surfaces across six signs in
`ai26.v3.yaml`. A hard-coded list here would be a fourth vocabulary to keep in sync with Collection,
Analysis and Visualization.

## Measured run (2026-12-09, NooPunk, `gemma4:e2b`)

Four records, 3.9 s total:

| record | language | decision | signifiers |
|---|---|---|---|
| Finnish law/AI post | fi 0.76 | approved | `artificial_intelligence`, `data_centre` |
| English LLM/regulation post | en 0.80 | approved | `algorithm`, `large_language_model` |
| English weather post | en 0.95 | drop | — (`no_signifier_match`) |
| Swedish AI post | sv 0.70 | drop | — (`language_not_allowed`) |

spaCy is not installed here, so `entities` is empty and `tool_versions.spacy` says why.

### Two findings from that run

- `gemma4:e2b` is a **thinking model**: without `"think": false` it spends the whole token budget on
  the reasoning trace and returns an empty `content`, which looks exactly like a malformed answer.
  The request now disables thinking and retries without the field on older servers that reject it.
- The language profile listed `finland` under Swedish, so any English sentence mentioning Finland was
  classified Swedish. Proper nouns are now removed from every profile.

## What this step does not do

- No translation, no stemming, no sentiment, no topic classification.
- No entity-based filtering, no ontology linking, no graph writes.
- No deletion: a dropped record keeps its text, its reason and its model identity.
