# The shared codebook in Phase 1 (#222)

`src/laclaugpt_data_analysis/shared_codebook.py` reads the umbrella repository's shared codebook
(`LaclauGPT/codebooks/`, format version 1) and finds a sign's **matched form** in a source. It is a
reader and a lexical locator, not an analyst.

## What it does

1. **Loads the signs.** `load_shared_codebook()` reads `kind: sign` entries only: one stable id, the
   English and Finnish labels and definitions, the Wikipedia reference per language, and the
   signifiers grouped as `icons`, `indices` and `symbols`. Formations and topics are ignored here —
   they are aggregation labels, not terms an annotator recognises. An unknown `format_version`, a
   missing id or a duplicate id is refused rather than guessed at.
2. **Finds the forms.** `scan_signifiers()` matches the listed signifiers as whole words,
   case-insensitively, longest form first and non-overlapping, and returns the character span of
   every occurrence. Inflected forms must be listed in the codebook — the matcher does not stem
   Finnish, because a stemmer would invent matches the codebook never authorised.
3. **Produces the annotation.** `SignMatch.as_annotation()` returns `entry_id`, `label` in the
   requested language, `matched_form`, `signifier_group`, `location` (character span),
   `source_url`, `codebook_id`, `codebook_version`, and `display` (`Tekoäly (ai26 2026-12-08)`).
   That is the traceability the issue asks for: the form, where it is, which source, which label,
   which version.
4. **Feeds Phase 1's own vocabulary.** `phase1_entries()` gives the same signs in the entry shape
   the Phase 1 codebook already uses (`id`, `label`, `aliases`, `definition`, `provenance`,
   `metadata`), with `sign.<entry_id>` as the Phase 1 id and the shared id preserved in
   `metadata.shared_entry_id`.

Verified against the real file: `codebooks/ai26/ai26.v3.yaml` loads as `ai26 2026-12-08`, arena
`parliamentary`, six signs; a Finnish sentence matches `tekoälystä`, `tekoälyä`, `datakeskuksia` and
`artificial intelligence`, each with its span and the label `Tekoäly (ai26 2026-12-08)`.

## What it deliberately does not do

- **No inference from a match.** A matched form is a candidate. Whether the sign functions as an
  empty or floating signifier in that speech is an analytical result, and the codebook says so:
  “A keyword match alone does not establish that the term functions as an empty or floating
  signifier in a particular speech.”
- **No stemming, no translation, no synonyms beyond the listed signifiers.** If a form should match,
  it belongs in the codebook, where it is visible and reviewable.
- **No writes.** The module never edits a codebook and never writes into a record.

## Command line

```bash
PYTHONPATH=src python -m laclaugpt_data_analysis.shared_codebook \
  --codebook ../LaclauGPT/codebooks/ai26/ai26.v3.yaml \
  --language fi --source-url https://example.invalid/speech --text "Hallitus säätelee tekoälyä."
```

`--entries` prints the Phase 1 conversion instead of the matches.

## Relation to `laclaugpt/codebook_canonical.py`

`laclaugpt/codebook_canonical.py` is the human-pipeline reader (arena scope, backlog filtering,
annotation description). This module is the Phase 1 stable-core reader (sign load, form location,
entry conversion). Both read the same file and the same ids; neither owns the vocabulary, which
lives in the umbrella repository.
