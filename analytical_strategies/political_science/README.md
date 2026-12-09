# Political science: entity resolution and political classification

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. Entity
resolution is implemented as a separate, reviewable layer; classification remains a role and arena
vocabulary with no party list and no validated coding scheme.

The strategy has two layers. **Entity resolution** decides *who* is named, with abstention when the
evidence does not support an identity. **Classification** then reads the record's political content:
actors, positions, institutions and competition. Resolution comes first because a classification built
on a silent merge is not auditable.

## Why resolution comes before classification

The methodology note in the issue is the reason the order is not negotiable. Palonen et al. (2026, p. 181)
report 4,322 generated keyword/party clusters reduced to **127 human-approved** clusters. That is a reduction
in **cluster count** — it is *not* entity-linking precision, and it is *not* a target for new data. If the
project reads it as a quality number, it will optimise for fewer clusters, which is exactly the failure mode
that merges a party with its parliamentary group.

So: resolve identities first. Classification comes later, on top of identities that can be audited.

## The distinction this module is built around

| | mention | entity |
|---|---|---|
| what | one occurrence in one document | one identity across documents |
| holds | surface, offsets, language, source revision, evidence id, extraction method | type, jurisdiction, names and aliases, external ids, validity dates, review status |
| may change | never — the mention table is a record | by an explicit, reversible act |

A NER model produces **mentions**. It does not decide that *Marin*, *Sanna Marin* and *Sanna Marinin* are one
person, and it certainly does not decide that a party and its parliamentary group are the same.

## Linking pipeline

1. **Exact normalised name** — casefolded, de-accented, punctuation-stripped **for comparison only**. The
   stored surface keeps its diacritics; a registry that stores *Hyvönen* as *Hyvonen* has destroyed
   information it cannot recover.
2. **Declared alias**, including per-language forms kept separate from spelling variants.
3. **Fuzzy ranking**, blocked by entity type and jurisdiction. `difflib` by default — no new dependency, per
   the issue's "inspect before adding" rule; a caller may inject RapidFuzz when installed.
4. **Abstention**, which is the point. Below threshold, below margin between the top two, for a name of four
   characters or fewer, or when two identities declare the same alias — no link, and a review-queue entry.

**Short acronyms never link by similarity.** `Kok` is a party, a committee and a chemical formula depending on
context; a string metric cannot see that, so it does not get a vote.

**An exact collision still abstains.** If two identities legitimately declare the same alias, returning the
first registry hit would let insertion order decide an identity. It abstains with the reason recorded.

## Reversibility

`EntityRegistry.merge` keeps the source record, points it at the target, copies aliases and external
identifiers, and writes a `MergeRecord` with a reason. `split` restores it. A merge that deleted the source
would destroy the evidence a later reviewer needs in order to disagree.

Refused merges, enforced in types not conventions:

- **party → parliamentary group → European group.** Three kinds, three memberships, three date ranges. Never
  merged, however identical the acronym.
- **across entity types** — type is an identity property, not a label.
- **across jurisdictions** without an explicit crosswalk.

Party membership and office are **dated relations**, not permanent person attributes.

## The data-protection boundary

`assert_project_may_use_external_adapters` refuses EP24, Hungary26 and Brazil26 outright. External services
receive **names and type hints only**; `assert_only_names` rejects anything that looks like a passage.
`CachedAdapter` writes versioned snapshots so a link can be re-verified without the network, and rate-limits
itself.

`assert_registry_scope` refuses cross-project registry reads rather than filtering them — filtering would
still have loaded the other project's identities into memory.

## Mention producers: spaCy baseline vs approved aliases

Both produce **mentions**, never identities.

- `SpacyNerProducer` wraps a spaCy pipeline and keeps offsets verbatim. If the pipeline's offsets and the text
  disagree it raises rather than repairing, because an offset that cannot be re-checked is not evidence.
- `AliasRulerProducer` matches approved aliases, longest first and without overlap, so an abbreviation cannot
  hide the full form it abbreviates.
- `NullProducer` is the default: an unconfigured run extracts nothing rather than silently choosing a method.
- `compare_producers` returns one result per producer, keyed by name — the methods are **compared, not
  blended**, because merging them would destroy the disagreement that is the finding.

Every producer refuses to run without a `source_revision`: offsets refer to a revision.

spaCy is still not a dependency. The producer is duck-typed and tested against a stand-in pipeline, so the
contract is covered without pretending the library is installed.

## Crosswalks: validate, never resolve

`crosswalk.validate_crosswalk` checks rows against the registry and returns findings rather than a cleaned
file. An unknown entity, a type mismatch (a Party Facts party id filed against a person) or a missing snapshot
are reported. One identifier mapping to two entities — or one entity claiming two values from the same scheme —
is reported as a **conflict**, never resolved by "take the latest", which would delete the disagreement.
`merge_crosswalks` unions two files keeping both snapshots of the same identifier, because two observations at
two times are a change, not a duplicate.

## Output: the abstention is part of the record

`output.to_records` writes one JSONL row per mention carrying the mention as extracted (surface, offsets,
language, source revision, evidence id), the decision (entity, method, score, margin, or the abstention and its
reason), the candidates it was decided against, the provenance (producer, registry version, adapters, snapshots,
config digest, run id) and the review state.

Two rules are enforced rather than documented: a misaligned mention/result pairing raises instead of being
zipped anyway, and an abstention is written rather than dropped — a file containing only successful links
cannot be used to measure how often the linker refused, and refusal rate is the honest headline.

## Configuration

The disabled example for the entity-resolution layer is
`entity_resolution.settings.example.json`; it is a `Stage3Config` fragment, not the shared strategy
runner's settings file. The runner's classification settings are in `settings.example.json`.

```json
{
  "political_science": {
    "enabled": false,
    "entity_types": ["person", "party", "parliamentary_group"],
    "jurisdictions": ["fi"],
    "min_score": 0.90,
    "min_margin": 0.05,
    "external_adapters": [],
    "require_reviewed_links_for_graph": true
  }
}
```

## Not implemented, and not claimed

- **No spaCy *dependency*, and no measurement with it.** The producer exists and is tested against a stand-in
  pipeline; the library is not installed, so no span on real text has been produced by it here.
- **No real adapters.** ParliamentSampo, Party Facts, PolPaL, Wikidata and Finto are interfaces plus an offline
  fixture. No network call is made, and no snapshot of a real service exists here.
- **No gold set and no metrics on real data.** Precision, recall, F1, false merges, cross-language stability and
  review workload all require the private reviewed gold set. `coverage()` reports denominators so the eventual
  rates can be read honestly.
- **No private seed migration.** The EP24/Hungary26/Brazil26 workbooks, the reversible import manifest and the
  compatibility mapping are a separate private work item, as the issue states.

## Classification layer: the runnable strategy

The classification layer is the `political_science` analytical strategy. It uses the shared strategy
runner and remains disabled by default. It reads completed core results for one project and emits
actors, policy positions, institutions, competitions, an arena and a summary.

## Theory and research questions

The strategy applies a mainstream political-science reading to AI discourse, building on the parliamentary
arena of the EP24 case and on prospective FI27 material:

1. Which **actors** does the record name, with which institutional role?
2. Which **policy positions** are attributed, to whom, and on whose account?
3. Which **institutions** does the record treat as the decision site?
4. Which **competition** — electoral, policy, budgetary — does it stage, and over what?
5. Which **arena** is the record speaking from?

EP24 and FI27 context matters for interpretation, not for configuration: FI27 is a within-study Finnish
arena of AI26, and EP24 is a historical case. The strategy reads the project it is configured for and does
**not** create a project, launch reprocessing or move restricted data. Authorised EP24 reprocessing, when
a researcher wants it, is a separate reviewed operation.

## References

- The EP24 case and its published results (DOI [10.20901/an.23.06](https://doi.org/10.20901/an.23.06)),
  which define the parliamentary coding experience this strategy inherits.
- The AI26 project plan and the FI27 merge decision (within-study partition, provenance tag) — the
  authoritative statements of what the Finnish arena is.
- Comparative-politics conventions for party and institutional categories; the strategy records the
  record's own designations rather than imposing a canon.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`.
Quotations must be verbatim spans. Names, titles and designations are recorded verbatim and are not
normalised here: label normalisation is a separate, reviewed operation with its own registry.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "actors": [{"name": "…", "role": "ministry", "designation": "…", "evidence_ids": ["e1"]}],
  "positions": [{"issue": "…", "position": "…", "actor": "…", "attribution": "stated",
                 "evidence_ids": ["e1"]}],
  "institutions": ["…"],
  "competitions": [{"between": ["a", "b"], "over": "…", "evidence_ids": ["e1"]}],
  "arena": "parliamentary",
  "summary": "…"
}
```

## Settings and codebook

`settings.example.json` ships disabled and targets the AI26 project. `codebook.json` defines the actor
roles and arenas. It carries no party list on purpose: a party list invented in a configuration file
would silently normalise names that the label-curation step is supposed to decide.

## Model, tools, storage

Ollama or Qwen Cloud; optional read-only graph tool (off by default); MongoDB or SQLite. Results are
project-scoped, idempotent, and never written into the core record.

## Execution

```bash
python analytical_strategies/political_science/political_science.py --settings <file> --check
python analytical_strategies/political_science/political_science.py --settings <file> --dry-run
python analytical_strategies/political_science/political_science.py --settings <file> --limit 10
```

## Limitations

- **No party inference.** If the record does not state a party, the strategy records none; a party-level
  count built from these rows inherits that gap.
- **Arena is coarse.** One label per record; a record can stage two arenas at once.
- **Institutions are named, not modelled.** No formal veto-player or agenda-setting analysis is performed.
- **One record.** Coalition structure and competition are corpus-level phenomena.
- **Language.** English output over Finnish material, with Finnish designations kept verbatim.

## Human validation

Check every actor against the quoted span, then check that the role is the record's, not the reader's.
A position is accepted only if the record either states it or reports it with an identifiable source.
Anything inferred from context belongs in `limitations`.

## Files

| File | Purpose |
| --- | --- |
| `political_science.py` | Runnable classification strategy (shared runner). |
| `codebook.json` | Role and arena vocabulary for classification; no party list. |
| `settings.example.json` | Disabled runner settings for classification. |
| `entity_resolution.codebook.json` | Entity identity schema for the #833 layer. |
| `entity_resolution.settings.example.json` | Disabled settings for the entity-resolution layer. |

The entity-resolution layer itself lives in
`src/laclaugpt_data_analysis/stage3/political_science/` and is exposed through `Stage3Config`.
The private seed migration, reviewed gold set and real reference snapshots remain separate private
work items.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
