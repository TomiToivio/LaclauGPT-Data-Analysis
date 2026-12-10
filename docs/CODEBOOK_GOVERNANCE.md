# Codebook governance: a country-researcher-owned workflow

Closes the proposal task of #721. The evidence below was gathered in that issue's comments between
2026-12-03 and 2026-12-06; this document turns it into the workflow it asked for. It does not claim any
validation that was not measured — the limitations section says exactly what is untested.

## The question

How have comparable political-communication projects developed, reused, translated and validated
codebooks — and should this project reuse established frameworks, with country researchers rather than the
infrastructure developer owning national codebooks and interpretations?

## What the evidence supports

1. **A codebook is an instrument, not a label list.** From Berelson (1952) and Holsti (1969) onward the
   unit of observation, the category scheme and the counting procedure are three separate decisions, and
   the instrument carries its own justification. CAQDAS practice makes the point sharper: ATLAS.ti keeps
   *team project management* and *inter-coder agreement* apart, and treats memos and adjudication as the
   audit trail through which a definition changes. A static YAML of labels is not a codebook in this sense.
2. **Reuse of a shared scheme coexists with national coding.** The Manifesto Project shares one English
   category scheme across 67+ countries while country coders do the coding, and the dataset records *which*
   handbook version each observation used. Comparative Agendas goes further and states its design goal as a
   "common middle ground", handling local deviation with country/region codes rather than by rewriting the
   shared scheme.
3. **Agreement on the label is not agreement on the evidence.** REFI-QDA separates `.qdc` (the codebook)
   from `.qdpx` (the codebook *plus* code-to-selection links): exchanging code trees proves categories were
   shared and says nothing about whether coders marked the same span. Manifesto's own instructions separate
   segmenting a text into units from assigning a category to a unit. The Swedish political-tweet annotation
   study reports different agreement patterns for span and label annotation.
4. **Translation of the instrument is a quality-control process, not a lookup.** The European Values Study's
   TRAPD sequence — translation, review, adjudication, pretesting, documentation — is the transferable
   pattern. It does not make discourse codes measurement-equivalent across languages, and should not be
   cited as if it did.
5. **The country-owner hypothesis holds for interpretation, not for infrastructure.** The evidence supports
   local ownership of definitions, spans and adjudication; it does not support each country inventing its
   own category system. What would falsify the working position: a project where a centrally written scheme
   outperformed locally reconciled ones on span agreement, or where local variants were shown to be coder
   error rather than context.

## The workflow

Seven steps, each with the artefact it produces. Steps 1–2 are the owner's; 3–7 are shared.

1. **A versioned construct registry, owned centrally.** One definition per construct (empty signifier
   candidate, actor, action, affect, person, entity), with theoretical source and an explicit
   `not_equivalent_to` list. This is what `codebooks/` and the multimodal ontology already are. A construct
   is not a label: it is a definition with an evidence requirement.
2. **A local layer per country/language, owned by that country's researcher.** Local labels, local
   examples and counterexamples, local thresholds. The local layer may narrow a construct; it may not
   silently widen one. Recorded as a codebook entry with `provenance` naming the owner and the date.
3. **Span first, label second.** Coders mark the evidence span, then the category. Where the machine does
   it (Stage 1 evidence, Stage 0 signifier matching), the span is stored with char offsets or timestamps so
   a disagreement can be attributed to segmentation rather than to interpretation.
4. **A small double-coded anchor set, in every language.** Ten to twenty items per study, coded
   independently by two people, reported as *two* numbers: span agreement and label agreement. One number
   hides which failure occurred.
5. **Adjudication is data.** Every disagreement resolved in a memo that names the rule applied; the memo is
   versioned with the codebook. A codebook version without its adjudication record is not reviewable.
6. **The LLM proposes, the researcher disposes.** Model output is a candidate with evidence and
   confidence, never an approval. Where a model's candidate is accepted, the acceptance is recorded as a
   human decision with its author — the same rule the repository already applies to ontology terms and
   entity merges.
7. **Portability tested, not assumed.** Export the codebook (`.qdc`-equivalent) and a small coded sample
   (`.qdpx`-equivalent) and have a second team recover the span, the definition and the rationale. Each
   loss is recorded separately; a surviving label with a missing interval invalidates a segmentation
   comparison even when counts match.

## What this repository already implements

| Step | Where |
|---|---|
| versioned construct registry | `codebooks/README.md`, `codebooks/public/*.yaml`, `scripts/verify_codebooks.py`, `multimodality/ontology/multimodal_social_semiotics_v1.yaml` |
| local layer with provenance | codebook entries carry `provenance`, `language`, `country`; arena scoping in `ai26.v3.yaml` |
| span first | Stage 1 `evidence` with locators and offsets; Stage 0 signifier matches with character spans |
| anchor set / double coding | **not implemented** — no inter-coder harness exists in this repository |
| adjudication as data | review history on records (`review.history`); no codebook-level adjudication log yet |
| LLM proposes | Stage 0 and Stage 1 contracts require evidence and allow abstention; Stage 2 is review-only |
| portability | **not attempted** |

## Limitations

- No accuracy figure exists for any of this. The pilot that would measure it — raw NER vs aliases, exact
  vs fuzzy lookup, blind vs retrieved context on one reviewed sample — is specified in #833 and has not
  been run.
- The CAQDAS interoperability claim is about the *standard*, not about the specific software versions any
  team would use; that remains unverified.
- The Manifesto and CAP cases are quantitative content analysis of policy attention, not discourse
  theory. They demonstrate governance patterns, not category validity for Laclauian constructs.
- Translation quality is not equivalence. Multilingual results must report language-specific error, not an
  aggregate.

## Open decisions for the owner

1. Does the anchor set become mandatory before a codebook version is marked approved, or advisory until a
   second coder exists?
2. Is the adjudication log a file in `codebooks/` or a collection keyed by codebook version (the private
   admin dashboard in Data-Visualization#424 would want the latter)?
3. Does a country researcher's local layer ever override a construct definition, or only its labels,
   examples and thresholds?
