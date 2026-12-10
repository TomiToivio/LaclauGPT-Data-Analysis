# Political-science entity resolution: what is measured, and what is not (#833)

Companion to the code in `src/laclaugpt_data_analysis/stage3/political_science/` and to the optional step in
`analytical_strategies/political_science/linking_step.py`. Issue #833 asks for a spaCy baseline, exact and
fuzzy linking, optional reference adapters, a comparative evaluation and a review queue. The machinery
exists; this page records what each number means, so two runs can be compared without arguing about the
denominator.

## Two failures, never one number

The issue's own warning is that span and label disagreement get conflated. So they are scored separately:

| Failure | Measured by | Typical cause |
|---|---|---|
| The span is wrong or missing | `score_spans()` precision / recall / F1 | NER boundary, OCR, ASR, tokenisation of `Sanna Marinin` |
| The span is right, the identity is wrong | `score_links()` precision | alias collision, fuzzy threshold too loose |
| The identity is right, the mention abstains | `score_links()` recall | threshold too tight, alias missing from the registry |
| One person under two ids | `score_links()` `false_splits` | registry inconsistency, not a model problem |

`evaluate()` returns both halves plus a derived verdict sentence. The verdict is computed from thresholds
in code, not asserted in prose: span recall lagging precision means extraction is the bottleneck; link
precision below 0.8 means a party-level count would be corrupted; a false split means the registry, not the
linker, needs attention; an abstention rate over 0.3 means coverage is the problem.

## The rules that make the numbers honest

- **Precision is over linked mentions, recall over gold entities.** Coverage is reported beside them but is
  never a quality measure on its own — linking everything gives coverage 1.0.
- **Abstention is scored.** Abstaining where gold has an entity is a miss; abstaining where gold has none is
  correct and counted separately from `nil` (no candidate at all).
- **A gold mention with no result row is a miss**, not an absent row. An evaluation that only iterates over
  produced results can report any recall it likes.
- **A result for a mention outside the gold set is refused.** Silent dropping is how an evaluation flatters
  itself.
- **Spans are compared twice**: exact offsets, and overlap (IoU ≥ 0.5). A boundary disagreement and a missed
  entity are different failures and a single exact count hides which one occurred.

## What the plugin step does and does not do

`resolve_entities()` in `analytical_strategies/political_science/linking_step.py`:

- returns nothing unless `enabled` is true **and** a registry is supplied — an unconfigured project cannot
  link against a stale registry;
- refuses a registry scoped to another project (`assert_registry_scope`), because a cross-project link is
  how a party-level count acquires someone else's parties;
- uses the alias ruler by default — spaCy is not a dependency of this repository, and a producer that
  silently degrades to nothing would make a run look clean while extracting no mentions;
- refuses a mention without a source revision: offsets that cannot be re-checked are not evidence;
- writes `EntityLinkRecord`s with the mention, the decision, the rejected candidates and a config digest.
- `graph_eligible()` returns only **approved** links unless that requirement is explicitly relaxed, so an
  unreviewed identity cannot be published as fact.

## The gold set is a private instrument

Nothing in this repository contains real gold labels. The evaluation code, the metric definitions and the
synthetic tests are public; the gold set, the seed migration and any live reference snapshot are private
work items, as the issue states. The public contract a private gold set must satisfy:

1. one row per mention: `mention_id`, surface, `start`, `end`, language, `source_revision`, gold entity id
   or explicitly none;
2. the registry version used at labelling time;
3. for link evaluation, a mapping `mention_id → entity_id | None` where `None` means "no identity in this
   registry", not "unknown to the coder";
4. a note per language, because a Finnish genitive and a Swedish definite form fail differently.

## What is still open in #833

- The private seed import, the gold set and the reviewed crosswalks (ParliamentSampo, Finto, Party Facts,
  PolPaL, Wikidata) — private work.
- Live reference adapters: the interface, caching and project gating exist; no live endpoint is called from
  this repository, by design.
- The comparative pilot the issue asks for (raw NER vs aliases, exact vs fuzzy, blind vs retrieved context on
  one reviewed sample) needs the gold set before it can report a single number.
- Collection and Visualization handoff issues are separate repositories.
