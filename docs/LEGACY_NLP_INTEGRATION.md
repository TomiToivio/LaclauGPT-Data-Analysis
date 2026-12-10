# Legacy NLP meets Phase 1 multimodality (#228)

The legacy EP24 pipeline produced three lists: **topics**, **entities**, **sentiment**. Phase 1 asks three
different questions about the same material. This document is the join, and it is mostly a record of what
each legacy output is *not* allowed to become.

## 1. Topics → signifier candidates, never roles

| Legacy | Phase 1 |
|---|---|
| a topic label with a score, e.g. `immigration 0.82` | a **candidate signifier**: a label plus the material's own words for it |

A topic detector can say a text is about immigration. It cannot say that "immigration" functions as an
**empty signifier** in an equivalential chain, because that is a claim about how meaning is organised and it
requires the chain to be shown. So `signifier_candidates()` returns objects whose `role` is always empty and
whose `role_basis` reads `not_assigned_by_topic_detection`. Stage 2 may then assign a role with evidence, and
that assignment is reviewable.

The five topics the owner named — immigration, climate change, populism, the Ukraine war, the Gaza conflict —
are kept in `CONTEXTED_TOPICS` with a one-line note on why their meaning is contested. They are a starting
vocabulary, not a closed list: a topic outside it is still a candidate, it simply has no prior.

**Tooling.** `manifesto-project/manifestoberta-xlm-roberta-56policy-topics-{sentence,context}-2024-1-1` on
Hugging Face is the current published ManifestoBERTa (56 policy topics, XLM-R so it survives Finnish, 2024
release). It is a *policy-topic* classifier trained on manifestos, which is why its labels are comparable to
the codebook but not identical to it: the mapping from its 56 codes to our signifiers is a reviewable table,
not an automatic conversion.

## 2. Entities → one policy per spaCy category

spaCy already reports the category, and it used to be thrown away. `MentionRecord` now carries `label`, so the
policy below can be applied and the prompt can be told what it is looking at.

| Category | Treatment | Rule |
|---|---|---|
| `PERSON` | match and anonymise | On the approved public-role roster → keep the name. Not on it → grassroots → `anon:<sha256[:10]>`. An ambiguous match is *unresolved*, also anonymised: publishing a guess is worse than publishing a pseudonym. |
| `ORG` | link | Parties, AI corporations, advocacy organisations (MIRI, DAIR), agencies, universities. A firm mentioned once is noise with a capital letter. |
| `NORP` | link | Political and AI ideologies (socialist, conservative, populist, fascist; doomers, accelerationists). A position attributed in the material, never a property of a speaker. |
| `GPE`, `LOC`, `FAC` | geocode | Countries, regions, cities, facilities → map. Data centres are the case where AI discourse becomes infrastructure. |
| `PRODUCT` | catalogue | AI products first (ChatGPT, Claude), with the vendor when the material gives one. |
| `WORK_OF_ART` | catalogue | Ideological and scientific source texts ("The Singularity Is Near", "The Stack"). Citing a text is evidence of a tradition, not of agreement. |
| `EVENT` | timeline | Enters the timeline only with a `DATE`, the map only with a `LOCATION`. An undated event stays a mention. |
| `LAW` | catalogue | AI legislation above all (EU AI Act). |
| `LANGUAGE` | language gate | AI26 keeps Finnish and English. **EP24 is any language** — do not carry the AI26 filter into a legacy run. |
| `DATE`, `TIME` | timeline | Required for every event that enters the timeline. |
| `PERCENT`, `MONEY`, `QUANTITY`, `CARDINAL`, `ORDINAL` | ignore | Extracted, deliberately unused: statistics are a different study. |

`policy_for()` raises `UnknownCategoryError` on a label it does not know, so a spaCy upgrade reaches a human
instead of the bit bucket. `render_stage0_entities()` turns Stage 0's mentions into a prompt block with the
policy applied — approved persons named, everyone else `anon:` — and `build_user_prompt(..., stage0_entities=)`
places it in the prompt, so the model reads the extractor's output instead of re-deriving names from the
transcript and inventing roster decisions.

## 3. Sentiment → targeted sentiment

A single polarity per document is what a populist appeal is designed to hide: *"the elite is destroying us"*
is not negative-in-general, it is negative *about a named target*. The unit therefore becomes
`TargetedSentiment(target, target_kind, polarity, evidence_span, justification)`, and `validate()` refuses a
record lacking a target, evidence, or a justification that says what in the material carries the evaluation.
Mixed sentiment is reported separately rather than averaged, and quoted speech is not the speaker's
evaluation.

Legacy EP24 sentiment is retained as a descriptive attribute of a document and must never be reported as a
political evaluation — `LEGACY_SENTIMENT_NOTE` says so in the code, where it will be read.

### Is there an open-source targeted-sentiment tool? (measured 2026-12-10)

Yes, but with a caveat that decides the design:

- **PyABSA** — the maintained open-source ABSA framework (pip `pyabsa`, latest **2.4.3**). It covers ATSA
  (aspect-targeted sentiment) and ATEPC (extraction + polarity) with pretrained checkpoints. The caveat:
  it declares `requires_python >=3.10,<3.11`, so it will not install on this project's Python 3.12 venv
  (3.14 on the host). It is usable only in a dedicated 3.10 environment.
- **The checkpoints are usable without the framework.** `yangheng/deberta-v3-base-absa-v1.1` on Hugging Face
  (≈40k downloads, `text-classification` head, updated 2025-08) takes `(aspect, text)` and returns a polarity.
  That is ATSA through plain `transformers`, which is the route that fits our stack.
- **Finnish is the gap.** A Hugging Face search for `absa finish` / `aspect sentiment finnish` returns **no
  models**. So Finnish targeted sentiment has to come from (a) an English checkpoint on translated text,
  (b) an LLM producing the `TargetedSentiment` records with evidence, or (c) a fine-tune we would have to
  build. For AI26/FI27 the LLM route is the only one that works today, which is why the prompt asks for
  targets and evidence rather than a score.

## 4. What is not done here

- **No geocoding call.** `treatment == "geocode"` marks the mentions that belong on a map; the geocoder
  itself lives in the spatial module (`analytical_strategies/spatial_discursive_material_analysis`) and in
  `laclaugpt_geocode.py`. Wiring Stage 0's `GPE`/`LOC`/`FAC` mentions into it, with the data-centre
  register, is a separate change.
- **No timeline table.** The rule (event + date) is stated and applied in the prompt; storing timelines is
  Stage 3's material.
- **No EP24 re-run.** The legacy sentiment stays untargeted and is described as such.

## Editing note

This document is edited collaboratively by the collective intelligence: an assemblage of Tomi Toivio
(tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.
