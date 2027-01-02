# The European Union parliamentary arena (#313)

**Related Step 0 documents:** [`AI26_STEP0_RELEVANCE_GATE.md`](../AI26_STEP0_RELEVANCE_GATE.md) · [`STAGE0_AI26_LOCAL.md`](../STAGE0_AI26_LOCAL.md) · [`STAGE0_CLI_AND_DISPATCH.md`](../STAGE0_CLI_AND_DISPATCH.md) · [`STAGE0_SWITCHES_AND_REVIEW.md`](../STAGE0_SWITCHES_AND_REVIEW.md) · [`STAGE_0_PREPROCESSING.md`](../STAGE_0_PREPROCESSING.md) · [`EP24_COMPATIBLE_STAGE0_1.md`](EP24_COMPATIBLE_STAGE0_1.md) · [`EU_PARLIAMENTARY_ARENA.md`](EU_PARLIAMENTARY_ARENA.md).


Status: reviewable example policy and code support; **not activated**. The active policy lives in
the private runtime configuration. This document says what the arena is, why it differs from AI26,
and which parts are machine-checked.

## Why a separate arena policy

AI26 is AI-only outside Finland. EP24 is the 2024 European Parliament election short-video corpus:
ten countries, eleven languages, and a theme set that is *European election politics*, not AI. A
language or topic gate written for AI26 would silently delete most of EP24, so the EU parliamentary
arena is declared **wider than the rest of AI26** (owner decision, 2026-12-11):

- **Languages**: all EP24 languages — `en, fi, sv, fr, de, es, pl, pt, hu, bg, hr`.
- **Themes**: the key EP24 theme set is followed **permanently**, not per election cycle:
  campaign and campaigning; economy and finance; far-right parties; voters and voting; politicians;
  climate, sustainability and environmentalism; grievance politics; migration; security; democracy;
  EU institutions; European Parliament; euroscepticism; EU integration; elections.
- **Entities**: EU institutions and bodies, with public multilingual aliases. A European group is
  never merged with a member party (`analytical_strategies/political_science/entity_resolution.codebook.json`
  already states that rule; this policy keeps the entity kinds apart).

The theme set is a *retrieval* vocabulary. A topic match is not a finding, and a keyword list is
not a classification of an actor — the AI26 arena contract's rule applies unchanged.

## Translation in Stage 0

`translation:` in the policy enables the offline glossary translator (`stage0/translate.py`):

- it glosses researcher-approved surface terms into the target language on a **separate comparison
  copy**; the source text is never replaced, so evidence offsets and quotes stay checkable;
- it records `matched_terms`, `tokens_total`, `tokens_glossed` and `coverage` on every record, and a
  gloss is explicitly **not** a translation — unknown terms stay untranslated and the coverage
  exposes that;
- it never contacts a network service. EP24 material must not leave the host, and a translation
  call is exactly the place that rule would be broken by accident;
- a language with no glossary (or the target language itself) returns `no_glossary`, never a
  pass-through that could be mistaken for a rendering.

`mode: off` — the default in `Stage0Config` — means no translation step exists at all.

## Per-language synonym settings

Topic rules accept a `synonyms:` map (`{language: [terms…]}`). Each language's terms become their
own rule so one language's vocabulary does not dilute the coverage score, and matches merge back to
one report per topic id.

A deliberate limit, measured while building this: the local language identifier has no stopword
profile for Polish or Hungarian (returns `und`) and returns the script code `cyrillic` for
Bulgarian. The synonym rules are therefore **not gated** on the detected language — presence of the
terms is the evidence. Gating them would have produced a gate that never fires on the very
languages the arena exists for.

## What this change does not do

- It does not activate anything: `mode: enrich_only` is shadow mode, and the shipped AI26 policy is
  untouched (`translation_mode: off`).
- It does not change a locked step, prompt or codebook, and it adds no new ontology — the themes are
  strings from the researcher's own vocabulary.
- It does not carry corpus aliases: the private ontology normalization stays private; the public
  keyword sets are ordinary political vocabulary.
- It makes no empirical claim. A topic match in shadow mode is evidence to be audited, not a
  validated gate.

## Verification

`tests/test_issue313_stage0_translation.py` (12 tests) pins the rules above: original never
replaced, partial coverage recorded, uncovered language reported, default off, runner wiring, the
EP24 policy loading with all eleven languages and the theme set, and multilingual matching in
German, Polish and Bulgarian without a model.

Collaboratively edited by Tomi Toivio + LaclauGPT + Language + Internet.

LaclauGPT
