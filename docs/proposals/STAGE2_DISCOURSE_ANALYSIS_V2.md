---
document: docs/proposals/STAGE2_DISCOURSE_ANALYSIS_V2.md
status: review-only proposal
issue: 782
owner: Tomi Toivio
---

# Stage 2 discourse analysis v2: prompt, glossary, memo claims and graph projections

This is the review-only implementation of [issue #782](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/782).
It does **not** change the TOMI-LOCKED scientific core in
`discourse_theory/step_1_discourse_theory.py`, does not activate Stage 2, and does not wire anything into the
active pipeline.

The code is `phase2/contract_v2.py`; synthetic acceptance tests are
`tests/test_phase2_contract_v2.py`.

## 1. What the machine reading established

Read: *Hegemony and Socialist Strategy* preface and the definitional core of chapter 3; *On Populist
Reason* preface and the chapter 4 material on demands. Every quotation was checked against its printed page.
The remaining chapters are characterised, not quoted.

The four definitions (H&SS p. 105):

> “we will call articulation any practice establishing a relation among elements such that their identity is
> modified as a result of the articulatory practice. The structured totality resulting from the articulatory
> practice, we will call discourse. The differential positions, insofar as they appear articulated within a
> discourse, we will call moments. By contrast, we will call element any difference that is not discursively
> articulated.”

Partial fixation (p. 112):

> “Any discourse is constituted as an attempt to dominate the field of discursivity, to arrest the flow of
> differences, to construct a centre. We will call the privileged discursive points of this partial fixation,
> nodal points.”

Demand and the part claiming the whole (*On Populist Reason*, p. 86):

> “A demand is always addressed to somebody … the plebs sees itself as the populus, the part as the whole.”

> “the transition to a popular subjectivity consists in establishing an equivalential bond between them.”

Chapter map from the author's preface: chapter 4 — difference/equivalence, empty signifiers, hegemony;
chapter 5 — floating signifiers, heterogeneity; chapter 6 — representation, democracy.

Three consequences:

1. **Articulation is not proximity.** Coding “articulates” asserts that the linked terms' identities changed.
2. **Element/moment is a position relative to a discourse**, not a property of a word; every role code must
   name its configuration.
3. **Empty and floating signifiers are different chapters** (4 and 5); they must not be filed as one
   category.

## 2. System prompt

The prompt is project-neutral. `render_system_prompt(project_description, additional_context)` substitutes
only those two values; it contains no AI26, EP24 or other project-specific text. The full template is in
`phase2/contract_v2.py`.

It requires the model to:

- treat the Stage 1 evidence envelope as the only record under analysis;
- never claim to have seen or heard the original media;
- attribute quotations to the correct voice, including quoted opponents;
- give each claim a stable local label `[C1]`, `[C2]`, … and cite primary-record evidence IDs;
- distinguish articulation from proximity, and element from moment, relative to a named configuration;
- specify what an empty signifier represents and which rival articulations contest a floating signifier;
- assess popular logic only where the material constructs a people across distinct demands around a shared
  frontier;
- distinguish an antagonist from a legitimate adversary and from ordinary disagreement;
- end with a verdict, reasons and limitations; a neutral source may yield zero positive claims.

## 3. Glossary

Definitions are the books' own where quoted; the “coding test” is a proposed coding decision, not doctrine.

| Term | Definition | Coding test |
|---|---|---|
| Empty signifier † | A particular signifier whose content recedes as it represents a wider chain (ch. 4). | What does it promise beyond its particular demand? |
† The primary locus is \"Why Do Empty Signifiers Matter to Politics?\" in *Emancipation(s)* (1996); *On Populist Reason* ch. 4 refines the distinction. Cited from the author's own chapter map rather than from a page, because the supplied EPUB for the 2005 volume is unpaginated. |
| Articulation | A practice linking elements such that their identity changes (H&SS p. 105). | What does each linked term come to mean here that it did not mean apart? |
| Discourse | The structured totality produced by articulatory practice, including utterances, institutions and practices (p. 105). | Which relations give this practice its meaning? |
| Element | A difference not yet discursively articulated (p. 105). | Is its position actually unfixed in this material, or merely absent from the sample? |
| Moment | A differential position within a discourse (p. 105). | Which configuration fixes it, and for whom? |
| Field of discursivity | The surplus of meaning that prevents closure (p. 96). | Which alternative articulation can the evidence identify? |
| Nodal point | A privileged signifier around which meaning is partially fixed (p. 112). | Which other terms acquire their meaning through it? |
| Antagonism | A relation in which an other appears as blocking an identity's constitution. | What identity is blocked, and by whom? |
| Frontier | The division that organises political space around that blockage. | Which two sides does it produce, and who is placed where? |
| Hegemony | A contingent articulation through which a particular project assumes a wider representative function. | What claim to generality is made, and what independent evidence shows uptake, institutionalisation or resistance? |
| Democratic demand | An isolated claim addressed to a power (OPR p. 86). | What is sought, from whom, and is its satisfaction known? |
| Popular demand | A demand inscribed in an equivalential chain (p. 86). | Why do these demands go together *for this speaker*? |
| Equivalence / difference | Equivalence links distinct demands through a shared opposition while contents persist; difference keeps them separate (ch. 4). | Which distinctions survive the link? |
| Popular identity / people | A collective subject formed when a part claims to represent a wider community under a common name (p. 86). | Who is included under the name, and who is left outside? |
| Empty signifier | A particular signifier whose content recedes as it represents a wider chain or absent fullness (ch. 4). | What does it promise beyond its particular demand? |
| Floating signifier | A signifier whose fixation is contested between rival articulations (ch. 5). | What are the competing constructions, and whose are they? |
| Heterogeneity | What resists incorporation into a given space of representation (ch. 5). | Which demands escape the two-sided map? Missing data alone proves nothing. |
| Dislocation / blockage | A disruption of an existing order that leaves identities unsettled and opens the space for articulation. | What stopped working, for whom, and is the blockage presented as shared? |
| Representation | The process by which a representative's identity and the represented's are both transformed (ch. 6). | What changes in the represented when they acquire a representative or a name? |
| Affective investment | Attachment by which a name or object comes to embody a desired fullness. | What attachment is publicly performed, and to what object? |
| Agonism (Mouffe) | Conflict between adversaries who share an association and contest its direction. | Does the speaker grant the opponent standing to contest power? |

## 4. Memo claims and validation

The new `Claim` model records the source claim and its exact place in the frozen memo:

- `id` — `C1`, `C2`, …
- `kind` — `positive_assertion`, `rival_reading` or `limitation`;
- `evidence_ids` — source-local evidence; may be empty for a rival reading or limitation;
- `context_ids` — background only, never dischargeable as evidence;
- `subject_id` / `object_id` — candidate references;
- `relation_kind` — the interpreted relation, when there is one;
- `memo_char_start` / `memo_char_end` / `memo_span` — the exact memo span.

`validate_memo_projection` checks:

- the frozen memo hash;
- unique claim IDs and known evidence/context IDs;
- positive claims have source evidence, not context;
- every subject/object reference resolves;
- memo offsets reproduce the memo span exactly;
- `people_id` resolves to a `collective_identity`;
- a supported populist logic has all `demand_ids` in **one** undirected equivalence component.

The frontier-as-`Candidate.kind` change is recorded as a next schema version: the locked
`Candidate.kind` cannot gain a new value without a core change, so this review-only contract checks the
existing `frontier_id` reference instead of pretending it is already a node kind.

## 5. Graph projections

`project_to_falkordb` and `project_to_rdf` emit the same run-scoped graph:

| FalkorDB | RDF | Meaning |
|---|---|---|
| `(Run)-[:ABOUT]->(Record)` | `dt:about` | The run analyses one source revision. |
| `(Run)-[:HAS_CLAIM]->(Claim)` | `dt:hasClaim` | A provisional interpretation with memo span, kind and review state. |
| `(Claim)-[:SUBJECT]->(Candidate)` | `dt:subject` | Local participant in an interpreted relation. |
| `(Claim)-[:OBJECT]->(Candidate)` | `dt:object` | Second participant; unary claims use subject only. |
| `(Claim)-[:SUPPORTED_BY]->(Evidence)` | `dt:supportedBy` | Source-local evidence with locator, language and origin. |
| `(Claim)-[:CONSULTED]->(Context)` | `dt:consulted` | Background with separate provenance. |

`canonical_triples` normalises both representations to the same comparison set. `merge_falkordb` deduplicates
nodes and edges by identity, so replaying the same projection after a simulated outage does not create a
second claim.

## 6. Acceptance evidence

The synthetic tests cover:

- project-neutral prompt rendering and rejection of an empty project description;
- valid memo projection;
- unknown evidence;
- context used as positive evidence;
- `people_id` not a `collective_identity`;
- supported populist demands split across two equivalence components;
- memo span offset mismatch;
- dangling relation;
- FalkorDB/RDF canonical equivalence;
- idempotent replay with one claim node.

The tests call no model and read no restricted data.

## 7. What remains open

- Whether the glossary is one shared version or per-project versions.
- Whether `lookup_context` may reach restricted material, and under whose authorisation.
- Who approves entity aliases: the owner or a project reviewer role.
- Frontier as a first-class `Candidate.kind`, which requires a versioned core schema change.
- Activation and scientific validation of Stage 2, which are separate decisions.

---

**Human-in-the-loop editing note.** This Markdown is written collaboratively by the collective intelligence
assemblage **Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet**. The working formula is
**AI = Human + LLM + Language + Internet**. Tomi Toivio remains responsible for scientific decisions and
final text; agent contributions are proposals subject to human review.

LaclauGPT

## Artifacts in this repository

| Artifact | Path | Status |
|---|---|---|
| Project-neutral system prompt, memo projection, strict checks, canonical projections | `phase2/contract_v2.py` | implemented, review-only |
| Versioned discourse-theory glossary (20 terms, page-cited) | `phase2/glossary/discourse_theory_v1.yaml` | **proposed** |
| Glossary loader and prompt attachment | `phase2/glossary/__init__.py` | implemented |
| Glossary generator (so the YAML is reproducible) | `phase2/glossary/build_glossary.py` | implemented |
| Tests for the glossary and its attachment | `tests/test_issue782_discourse_glossary.py` | passing |

The prompt template says "Apply the accompanying versioned glossary". `phase2/glossary/__init__.py` is what
makes that sentence true: `attach_glossary()` appends the reviewed block, with the version named, and
leaves the prompt body untouched. `scope: extension` terms (agonism, from Mouffe's later work) are excluded
unless a caller asks for them, because a prompt that quietly widens the theoretical vocabulary is not the
prompt that was reviewed.
