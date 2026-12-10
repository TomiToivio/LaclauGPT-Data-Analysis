# Ontology mapping: legacy EP24, imported social semiotics, and our custom terms (#228)

Status: **proposal for owner review**, 2026-12-10. Issue #228 stays open — this records what exists,
what maps onto what, and where the ambiguity is, so the owner can decide term by term.

Scope: the six categories Stage 1 must now produce — Signifier, Actor, Action, Affect, Person, Entity
— set against the legacy EP24 categories and against the imported vocabulary the multimodal stages
already use.

## The ontologies in play

| Layer | File | What it holds | Status |
|---|---|---|---|
| Legacy EP24 categories | `src/laclaugpt_data_analysis/merge_registry.py` (`CATEGORIES`), EP24 codebooks, private workbooks | `entity`, `person`, `theme`, `topic`, `sentiment` — the vocabulary the 2024 corpus was annotated with | legacy, in use |
| Legacy EP24 public codebook | `codebooks/public/ep24_fi_pl_v2.yaml` | entity normalisation plus a small `signifier` / `topic` layer, privacy-safe | legacy |
| Imported social semiotics | `multimodality/ontology/multimodal_social_semiotics_v1.yaml` | Kress, Kress & van Leeuwen, van Leeuwen, Moreno Barreneche: modes, participants, vectors, modality, discourse | **custom, 41 terms, owner-reviewed additions** |
| Imported semiotics (classical) | same file, sources `saussure1916`, `peirce1931` | signifier/signified; symbol, icon, index | **new in this change** |
| Actor-network vocabulary | same file, source `latour2005` | actor, action, target | **new in this change** |
| Project codebooks | `codebooks/ai26/ai26.v3.yaml`, `codebooks/public/ai26_v2.yaml` | `sign` entries whose forms are the empty-signifier surfaces for AI26 | in use |
| NER tagset | spaCy (`PERSON`, `ORG`, `GPE`, `LOC`, `EVENT`, …) | labels on entity spans | **deliberately not imported** |

The decision in this issue is that we **do not** build a complete Social Semiotics ontology. The
imported layer stays what the multimodal stages actually use; the six categories below are the
interface to Stage 2 and Stage 3.

## Legacy EP24 → Stage 1 terminology

| Legacy EP24 | Stage 1 now | Relation | Note |
|---|---|---|---|
| `topic` (and `theme`, the same list under a second name) | `signifier` + `empty_signifier_candidate` | **narrowed and split** | A topic was already an empty-signifier claim. Now the *form* is the signifier, and only a text-convertible form that matches a codebook entry becomes a candidate. The emptiness is not asserted at Stage 1. |
| `sentiment` | `affect` (displayed) | **narrowed** | Legacy sentiment was a per-item polarity judgement. Stage 1 records only the cue that displays affect; the judgement belongs to Stage 2. |
| `affect` | `affect` | **same in name, different owner** | Legacy `affect` and Stage 2 `affect` may be the same construct — flagged below, not resolved. |
| `person` | `person` | **narrowed by arena** | Same category, but identification is now arena-gated: parliamentary and elite persons are named, grassroots participants are anonymised. |
| `entity` | `entity` | **same, with a coarse type** | Surface form plus `organisation / location / event / product / law / institution / other`. The spaCy mapping is deferred. |
| — | `actor`, `action` | **new** | No legacy equivalent. Added because a video describes who does what, and later stages need the triple, not a bag of names. |

## Where the new terms sit inside the imported ontology

The six categories are not free-standing: three of them already have an imported term beside them.

| New term | Imported neighbour | Relationship |
|---|---|---|
| `actor` | `represented_participant` (Kress & van Leeuwen 2006) | The imported term is the *visually represented* participant; `actor` is the ANT-style agent that performs an action, which may also be audible or only inferred from a voice. Recorded as `actor realised_as represented_participant`. |
| `action` | `vector` / `narrative_structure` | The imported terms describe action *as composition* (who is connected to whom by a line of action). `action` is the predicate with a target. Deliberately `not_equivalent_to`. |
| `affect` | `displayed_affect` | The same idea; `affect` is the interface name used by later stages, `displayed_affect` the source term. Recorded as `affect instantiates displayed_affect`. |
| `signifier` | `motivated_sign`, `sign_making` | Saussure's form side of the sign; Kress's motivated sign is a claim about *why* the form was chosen. Kept distinct. |
| `sign_type` | — | Peirce only; nothing imported covered symbol/icon/index. |
| `person`, `entity` | — | No imported equivalent; they are the study's own categories. |

## Ambiguities — named, not resolved

1. **Sentiment vs Affect vs `displayed_affect`.** Three names could be describing one thing. Working
   position in this change: Stage 1 records *displayed cues* only; a labelled emotion is a Stage 2
   reading. If Stage 2's `affect` turns out to be the same object as legacy `sentiment`, one of the
   two names should retire — an owner decision.
2. **Person vs Actor vs Author.** The author of a post is often the actor in the video and often a
   named person. This change keeps them as three references and forbids copying an anonymised name
   into another field, but it does not decide whether Author becomes a first-class term.
3. **Entity vs Person.** A party is an organisation and a politician is a person; a party account
   posting about its leader produces both. The boundary is the arena rule, not the NER label.
4. **Topic and Theme being one list.** Confirmed in `merge_registry.CATEGORIES`, which carries both
   names. Stage 1 uses the codebook entry id, so the duplication does not propagate.
5. **Signifier without a text equivalent.** Such a signifier is recorded (`text_convertible: false`)
   and is *not* a candidate. Whether it should later become a codebook entry of its own is open.

## What was implemented in this change

- Eight terms added to `multimodality/ontology/multimodal_social_semiotics_v1.yaml` — `signifier`,
  `sign_type`, `empty_signifier_candidate`, `actor`, `action`, `affect`, `person`, `entity` — each with
  definition, source keys (`saussure1916`, `peirce1931`, `latour2005` added), evidence requirement and
  `not_equivalent_to` guards; plus the relations that connect them to the imported terms.
- `multimodality/schemas/mm_analysis_v1.json`: `stages.stage1_description.terminology` with six arrays,
  every item required to carry evidence. Optional in the schema so previously stored records stay
  valid; required by the prompt and by the Pydantic model.
- `multimodality/stage1_output.py`: `Terminology` and its item models, with the cross-item checks a
  JSON schema cannot express — an action names an existing actor, affects resolve, ids are unique, a
  grassroots person is anonymised, and an empty-signifier candidate carries a codebook id and a
  text-convertible form (`Stage1OutputV2`, `schema_version: stage1.multimodal/2`).
- `multimodality/system_prompts/mm_stage1_description.md`: rewritten from "transcription" to
  "description and terminology", with the legacy mapping stated for the model.

## Deliberately not done

- **spaCy labels → our entity types.** Its own issue, as the owner said.
- **Graph nodes and edges** for the six categories: `mm_store` still maps the previous node labels;
  extending it is a schema decision, not a prompt edit.
- **Codebook entries** that would make particular signifiers candidates: those are the owner's
  vocabulary, reviewed one term at a time.
- **Closing #228.** The owner asked for a deep look first.
