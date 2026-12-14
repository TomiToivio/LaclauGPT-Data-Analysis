# Discourse-theory terminology → field map (#370, December 2026)

The December deliverable of [LaclauGPT#370](https://github.com/TomiToivio/LaclauGPT/issues/370): a
minimum viable glossary for the **existing** Laclauian discourse analysis, every term mapped to a field
that already exists — or a precise statement of the gap, its interface and the smallest fix. It reads
the code; it changes none of it.

| Artefact | What it is |
|---|---|
| `phase2/glossary/discourse_theory_v1.yaml` | the reviewed glossary (#782): 19 core terms + 1 extension, each with a citation and a coding test |
| `phase2/glossary/term_field_map_v1.yaml` | this issue's mapping: term → Stage 2 field → canonical field, or a declared gap |
| `phase2/glossary/field_map.py` | the checker: resolves every path against the real models, so the map cannot drift |
| `tests/test_issue370_terminology_mapping.py` | 19 synthetic tests, including the one record that exercises every mapped field |
| `docs/DISCOURSE_THEORY_TERMINOLOGY_MAP.md` | this note |

Nothing here activates Stage 2, edits the locked core, adds a field or introduces a dependency.

## The three layers, and which one is locked

| Layer | Where | Status |
|---|---|---|
| **Stage 2 scientific core** — `DiscourseAnalysis`, `InputRecord`, `validate_analysis` | `discourse_theory/step_1_discourse_theory.py` | **TOMI-LOCKED.** Imported read-only by everything below; not modified here. |
| **Phase 2 envelope** — identity, provenance, normalisation, review object | `phase2/schema.py`, `phase2/structured_output.py` | review artefact; stores the locked model's output in `phase2__analyses` |
| **Canonical record** — `CanonicalRecord.analysis` | `src/laclaugpt_data_analysis/canonical.py` | the cross-module contract surface (umbrella `docs/CANONICAL_DATA_CONTRACT.md` §9–§10) |

A term "has a field" only if the field is in one of the models above and resolves — that is what
`field_map.py` proves, rather than what a document asserts.

## What was actually consulted

Read, not characterised. Page numbers are the printed pages verified against the copies on disk; the
public repository carries the locator and the short definition, never the text.

| Source | Edition / copy | What was read | Status |
|---|---|---|---|
| Laclau & Mouffe, *Hegemony and Socialist Strategy* | 2001 Verso 2nd ed. (1985 original); 218 pp | preface; ch. 3 definitional core — **p. 105** (articulation, discourse, moment, element), **p. 96** (surplus of meaning), **p. 112** (nodal points, partial fixation) | targeted reading; quotations verified against the page. PDF pages run **20 behind** the printed ones on this copy |
| Laclau, *On Populist Reason* | 2005 Verso; 252 pp | preface (the author's own chapter map: empty signifier ch. 4, floating signifier and heterogeneity ch. 5, representation ch. 6 — printed pp. ix–xi); **p. 86** (demand addressed to a power; plebs → populus; democratic → popular demands); **p. 82** and **p. 97** (equivalential chain) | targeted reading; quotations verified. PDF pages run **4 behind** |
| Mouffe, *The Democratic Paradox* (2000), *On the Political* (2005) | — | agonism only, as the glossary's one extension | cited, not read for this note |
| The repository's own sources | `docs/PHASE2_DISCOURSE_THEORY.md`, `docs/LEGACY_DISCOURSE_PARITY.md`, `docs/CANONICAL_DATA_CONTRACT.md`, the locked prompt | the implementation's actual input/output contract | read in full |

**Not read, and not claimed:** HSS chapters 1–2 and 4, the Gramsci chapter; *On Populist Reason*
chapters 1–3 and 7–8 (characterised from prior familiarity, not from this copy); the wider Laclau and
Mouffe bibliography; the influences (Saussure, Gramsci, Barthes, Althusser, Foucault, Derrida,
Wittgenstein, Rorty, Lacan, Žižek) and the later literature (Howarth, Glynos, Stavrakakis, Marchart,
Torfing, Norval, Carpentier, Palonen/HEPP). They are the deferred queue of #370, not a gate on the
pipeline.

## The terms #370 names, and where they live

`status` is one of **mapped** (a field carries it in both layers), **partial** (a field carries part of
it, or only one layer carries it), **absent** (no field carries it, and the gap says what to do),
**extension** (not part of the core).

| Term | Definition in the glossary | Citation | Stage 2 field (locked) | Canonical field | Status |
|---|---|---|---|---|---|
| signifier | not in the reviewed glossary (see gap G4) | — | `nodes[].kind == "signifier"` | `analysis.signifiers` | mapped |
| articulation | a practice linking elements so their identities change | HSS p. 105 | `relations[].kind == "articulates"` | `analysis.relations` | mapped |
| nodal point | a privileged point around which meaning is partially fixed | HSS p. 112 | `signifier_roles[].role == "nodal"`, `relations[].kind == "organizes_meaning"` | `analysis.nodal_points` | mapped |
| antagonism | an other appears as blocking an identity's constitution | HSS ch. 3 | `relations[].kind == "obstructs_identity"` (+ `nodes[].kind == "opponent"`) | `analysis.antagonisms` | mapped |
| frontier | the division organising political space around a blockage | OPR ch. 4 | `populist_logic.frontier_id` | `analysis.frontier` | mapped |
| empty signifier | a particular signifier whose content recedes as it represents a chain or absent fullness | OPR ch. 4 | `signifier_roles[].role == "tendentially_empty"` | `analysis.empty_signifier_candidates` | mapped |
| floating signifier | a signifier whose fixation is contested between articulations | OPR ch. 5 | `signifier_roles[].role == "floating"`, `relations[].kind == "contests_meaning"` | `analysis.floating_signifiers` | mapped |
| equivalence / difference | linking distinct demands through a shared opposition vs keeping them apart | OPR ch. 4 | `relations[].kind == "equivalence"` / `"maintains_difference"` | `analysis.equivalence_chains` / `analysis.difference_chains` | mapped |
| democratic demand | an isolated claim addressed to a power | OPR p. 86 | `nodes[].kind == "demand"` (outside `populist_logic.demand_ids`) | — | partial |
| popular demand | a demand inscribed in an equivalential chain | OPR p. 86 | `populist_logic.demand_ids` + an `equivalence` relation | `analysis.equivalence_chains` | partial |
| popular identity | a collective subject whose part claims to be the whole | OPR p. 86 | `populist_logic.people_id`, `nodes[].kind == "collective_identity"` | `analysis.collective_subjects` | partial |
| hegemony | a contingent articulation through which a particular assumes a wider representative function | HSS ch. 3 | `hegemonic_candidate` | — | partial |

The remaining reviewed terms: `discourse` (partial: the record as a whole; `analysis.discourses` is
retired), `element` / `moment` (partial: Stage 2 only), `representation` (partial: Stage 2 only),
`affective_investment` (partial: canonical `analysis.affects` loses the typed investment),
`field_of_discursivity`, `heterogeneity`, `dislocation` (absent, and none should be added),
`agonism` (extension, correctly unmapped).

## Evidence, provisional inference, confirmed interpretation

The issue asks for three states to stay distinguishable. They already do, in three different places,
and the map names each carrier:

| State | Carrier | What enforces it |
|---|---|---|
| **Evidence** | `Evidence(id, source_id, text, locator, kind)` with `kind ∈ source_text, stage1_observation, context` | `validate_analysis()` rejects any candidate, relation, role or populist claim citing an evidence id that is not in the envelope. A Stage 1 description is evidence of a description, not of an underlying political meaning — the locked prompt says so. |
| **Provisional inference** | `Candidate.interpretation`, `Relation.interpretation`, `SignifierRole.interpretation`, `DiscourseAnalysis.interpretation`; canonically `DiscourseObject.review_status` / `Relation.review_status = PROVISIONAL` | the interpretation fields are required by the locked model; every canonical object defaults to `PROVISIONAL` |
| **Researcher-approved interpretation** | `ReviewSection.status ∈ ACCEPTED, CANONICAL` with `reviewer`, `reviewed_at`, `review_events[]`; epistemic type `CONFIRMED_INTERPRETATION` | human review only. No pipeline promotes a state, and the cross-module contract check fails if a provisional record arrives promoted. |

Two consequences worth stating plainly. First, **the locked Stage 2 record has no review field at
all** (`DiscourseAnalysis.model_fields` has no `review`), so review is a property of the canonical
record; a Stage 2 → canonical projection must set it explicitly rather than leave it to a default.
Second, a `CANDIDATE_INTERPRETATION` never becomes `CONFIRMED_INTERPRETATION` by re-running a model.

## Gaps, with the smallest fix and the interface it touches

| # | Gap | Terms | Interface | Smallest fix | Approval |
|---|---|---|---|---|---|
| G1 | The canonical `AnalysisSection` has **no demands field**, so the theory's unit of analysis cannot be stored there | democratic_demand, popular_demand | `canonical.py::AnalysisSection`, Stage 3 knot readers, visualization | add `demands: list[DiscourseObject]` and project Stage 2 demand nodes into it | **needed** |
| G2 | Several Stage 2 distinctions are dropped in the canonical projection (`signifier_roles`, `hegemonic_candidate`, the typed populist logic) | element, moment, hegemony, popular_identity, representation, affective_investment | `canonical.py::AnalysisSection` | carry `signifier_role` (typed field or `DiscourseObject.metadata`), the candidate id, and type `formula_of_populism` against `PopulistLogic` | **needed** |
| G3 | No review field on the Stage 2 record; the phase 2 envelope's `review` is an untyped `{}`; only the canonical record is typed | — | `phase2` envelope schema, `ReviewSection` | constrain the envelope's `review` to the canonical `ReviewStatus` vocabulary, and require reviewer + timestamp for `ACCEPTED` | **needed** |
| G4 | The issue names `signifier`; the reviewed glossary defines only its empty and floating variants | signifier | `discourse_theory_v1.yaml`, which is rendered **into the Stage 2 prompt** | add one entry with a verified citation — a prompt change, so it waits for the owner | **needed** |
| G5 | `field_of_discursivity`, `heterogeneity`, `dislocation` have no field | — | none | none: they are conditions of a discursive field, not observations of one source. `analysis.abstentions` is the analyst declining to code, not the outside of a space of representation | not requested |

G1–G3 are filed together as [Analysis#918](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/918), which carries the evidence, the proposed shape and the boundary that the locked core is not to be touched by the fix.

A synthetic regression test covers every row: `field_map.check()` resolves each mapped path against the
live models, and `test_canonical_has_no_demands_field_today` fails the day G1 is fixed so the map is
updated rather than left describing a schema that changed.

## Ambiguities worth recording

- **Empty is not floating, and neither is vagueness.** Empty: a particularity that recedes so a chain
  or an absent fullness can be represented (OPR ch. 4). Floating: a fixation contested between rival
  articulations (OPR ch. 5). The locked prompt requires evidence for both and refuses ambiguity alone;
  the glossary keeps them in separate entries and the schema in separate enum values.
- **Discourse is a totality, not a text.** HSS p. 105 makes discourse the structured totality of
  articulation, including institutions and practices. A corpus is evidence *of* a discourse; it cannot
  *be* one. That is why Stage 2 has no per-source "discourse" field, and why the retired canonical
  `analysis.discourses` should not come back.
- **Antagonism is not disagreement, and dislocation is neither.** `obstructs_identity` records a
  blockage of an identity's constitution; ordinary opposition is `opposes`; a dislocation is a
  disruption of an order that leaves identities unsettled and is inferred across sources and time.
  Collapsing them would put a category error into the data.
- **Hegemony cannot be established per post.** `hegemonic_candidate` names a claim to wider
  representation; uptake, institutionalisation and resistance need corpus and historical evidence.
- **Affective investment is not sentiment.** The locked model has `invests_affect` and
  `affective_attachment`; the canonical record's `analysis.sentiments` is explicitly not that
  (`LEGACY_DISCOURSE_PARITY.md`).
- **Fixing the page offset.** Page numbers quoted here are printed pages. The copies on disk have PDF
  pagination offset (HSS −20, OPR −4), so a future reader who re-derives a locator from a PDF page must
  apply the offset or they will cite the wrong page.

## EP24 compatibility and privacy

- The Stage 2 envelope keeps `source_id` and evidence locators; EP24 legacy fields are not renamed or
  removed by this note or by the map.
- The mapping adds no field, so no legacy consumer changes behaviour.
- Every test fixture here is synthetic (`https://example.invalid/...`, invented sentences). No
  restricted EP24 data, no private corpus, no cloud call: the tests import models, not endpoints.
- EP24 inference stays local; nothing in this deliverable is a reason to send material to a cloud
  provider.

## Verify it

```bash
.venv/bin/python -m pytest tests/test_issue370_terminology_mapping.py -q   # 19 offline tests
.venv/bin/python -c "from phase2.glossary import field_map; print(field_map.check())"   # []
```

## What remains, and is not blocking

The deferred reading queue of #370 (full Laclau/Mouffe bibliographies; Saussure, Gramsci, Barthes,
Althusser, Foucault, Derrida, Wittgenstein, Rorty, Lacan, Žižek; Howarth, Glynos, Stavrakakis,
Marchart, Torfing, Norval, Carpentier; Weatherby, Heiskala; Palonen/HEPP and the EP24 paper authors).
None of it is a prerequisite for the December core; Rorty, Wittgenstein and Žižek are the priority for
later theory work. The reading notes live in the private literature workspace, which is where source
excerpts belong.

Edited collaboratively by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!
