# Multimodal ontology workflow (#228, Phase 1)

Status: working note, 2026-12-08. It records how one ontology term travels through the five
representations, what already exists in this repository, and what is deliberately blocked on the
owner. It does not define any term: the owner supplies them one at a time and reviews each.

## The representations a term must reach

| Representation | Where it lives in this repository | State |
|---|---|---|
| Glossary entry (term ID, definition, labels, examples, counterexamples, allowed relations, evidence requirements) | no glossary file yet — first term will create it | **missing, by design** |
| Shared codebook entry | `codebooks/` (schema in `codebooks/README.md`, examples and `public/` templates) | exists |
| Codebook loader / operational distribution | `src/laclaugpt_data_analysis/codebooks.py` (#222) | exists; Redis distribution is the target |
| System prompt wording | `multimodality/system_prompts/*.md`, embedded fallbacks in each `step_*.py` | exists; Step 2 integrity guarded by `tests/test_issue_228_step2_prompt_integrity.py` |
| Structured output schema and validation | per-step output handling in `multimodality/` | partial |
| Graph schema mapping | Stage 3 graph boundary (#758) | boundary only; no term-level mapping yet |

A term is not complete until it exists in every row. A term that exists only in the glossary is a
dictionary entry, not an ontology.

## The gate, per term

1. The owner supplies the term with definition, theoretical sources and intended analytical meaning.
2. Agree the stable ID, definition, labels (fi/en), examples, counterexamples, allowed relations and
   evidence requirements — and **name the ambiguities** rather than resolving them silently.
3. Land the changes in the glossary, codebook, prompts, schema and graph mapping in one reviewed
   change, with a test that would fail if the representations drift apart.
4. Test end-to-end on synthetic or authorised examples; request the owner's review before the next
   term.

## What blocked, and on what

- **The first term.** #228 says explicitly: do not generate the ontology in advance. Nothing here
  can proceed past scaffolding until the owner supplies term one.
- **The private codebook editor and Redis distribution.** These belong to
  `TomiToivio/LaclauGPT-Data-Visualization` (#424) and need its dashboard; this repository is a
  consumer. The loader from #222 is the consumer side.

## Step 2 prompt: a decision recorded, not a change

On 2026-12-08 the owner asked whether the previous Step 2 prompt should be restored. It was verified
intact — identical text in both copies, and identical to the sibling Multimodal-Analysis repository
(2856 characters) — so nothing was rewritten. The consequence is explicit:

- The Taylor (2003) time-aligned four-field transcription scheme proposed for Task 1 of #228 is an
  **addition** to be agreed with the owner. It must not silently replace the methodological system
  prompt, which is the instrument the manuscript describes.
- `tests/test_issue_228_step2_prompt_integrity.py` fails if the two copies diverge, if a section
  heading disappears, or if a negative instruction is dropped.
