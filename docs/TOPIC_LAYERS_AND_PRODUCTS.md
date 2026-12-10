# Three vocabularies, three products, three instruments (#866)

This page records the design decisions behind `multimodality/topic_layers.py`,
`multimodality/nlp_instruments.py` and the Stage 1 interoperability prompt. It exists because the same
word — "topic" — was doing three different jobs, and the collision would eventually have produced a
scientific error rather than a bug.

## 1. Three vocabularies that must not be merged

| Layer | What it is | Where it comes from | What it may do |
|---|---|---|---|
| `ManifestoTopic` | A position in the Manifesto Project's closed 56-policy vocabulary | ManifestoBERTa (`manifestoberta-xlm-roberta-56policy-topics-2024-1-1`) | Comparison with the manifesto literature. **Never** a discursive role. |
| `LLMTopic` | A label a model produced from the material | Any extraction prompt | May match an approved signifier (exact / alias / fuzzy / none) and may match a manifesto code. Still not a role. |
| `Signifier` | A Saussurean unit occurring in the material | Stage 1 multimodal analysis | The only layer that can be *tested* as an empty, floating or nodal candidate — and only as a candidate, for review. |

The `role` field on `ManifestoTopic` is fixed at `None` with `role_basis = "manifesto_code_is_not_a_discursive_role"`.
That is not decoration: it makes the wrong use impossible to express casually. A code carries its `model` and
`vocabulary_version`, because the 2023 and 2024 checkpoints are different instruments and a table that mixes
them is not a comparison.

Matching is conservative on purpose. `match_signifier()` returns exact, alias or fuzzy matches against the
approved list, with `FUZZY_THRESHOLD = 0.86`: a wrong match silently attributes one actor's discourse to
another, while a missed match costs a review. `none` is a recorded result, not a failure — an unmatched topic
is how the vocabulary grows.

## 2. Where each instrument sits

**ManifestoBERTa — Stage 0/1, after the transcript exists.** The classifies the transcript (and/or the text
content) once it is available, because before that there is nothing to classify. It is an optional
instrument: `ManifestoClassifier.classify()` returns `unavailable` with the reason when `transformers` or the
model is absent, so a host without torch can still run every other stage. An absent instrument is recorded as
absent — never as "no topics found".

**Google Translate — Phase 0.** It exists so that English-only instruments can read Finnish material. The
adapter is **disabled by default** (`Translator(enabled=False)`) because it is an external service, and
translated text is marked as translated when it reaches sentiment: a polarity computed on machine translation
is a different observation from one computed on the original.

**NewsSentiment — the English baseline.** `NewsSentimentBaseline` returns a polarity per text; it is a baseline,
not a truth. The project's unit is a sentiment *about a target*, so `compare_sentiments()` pairs LLM targeted
sentiments with baseline readings by exact target and reports disagreements and unpaired items instead of
averaging them. A wrong pairing would manufacture agreement, so unmatched items are listed, not guessed.

**spaCy — Stage 0.** Its labels and per-category treatments are in `legacy_nlp_bridge.py` (#228).

**Metadata — an enrichment source with lower standing than evidence.** `MetadataFacts` holds what the platform
asserts: publication time, tagged place and coordinates, author handle, hashtags, platform-provided entities.
Each is a *source's* assertion. Where metadata disagrees with the NLP layers, both are recorded.

## 3. The author, the hashtag, and who gets named

The author is three things at once, and the distinction between them is analytic:

- an **Actor** that posted (`author_facts()` → `actor_kind`: person, organization, unknown);
- an **Entity** in the graph (`project_graph()` emits `author → posted → post`);
- a **Person** only when the roster knows them. An organisation's own channel speaks for the organisation;
  a person not on the approved public-role roster is grassroots and appears as `anon:<sha256[:10]>`, and an
  ambiguous match is `unresolved_ambiguous` — also anonymised.

Hashtags are written text an actor chose, so each is read through both vocabularies
(`hashtag_candidates()`): as a topic and as a signifier form, with `candidate only` when neither list
contains it. The approved lists are maintained in the codebook — that is what makes them updatable in real
time and editable from the admin dashboard later, rather than hard-coded here.

**Alias lists** follow the same rule: `match_signifier()` takes `{signifier_id: [surface forms]}` and treats
index 0 as the canonical form and the rest as aliases, so an alias is reported as an alias and not as an
exact match. The list lives in the codebook alongside the term it belongs to.

## 4. Three products from one extraction — and why step 5 stays one prompt

Tomi asked whether this fits in a single structured prompt at `step_5_postprocess.py` or needs more steps.
The answer recorded here: **one extraction, three deterministic projections.**

- The *extraction* is one act — a model reads the analysis and the material and returns topics, signifiers,
  entities, sentiments, events and metadata facts. Splitting it into three prompts would make three models
  disagree about the same material and give us no way to say which one was right.
- The *projections* are not analysis. `project_graph()`, `project_timeline()` and `project_map()` are pure
  functions over the extraction: they cannot invent a relation, a date or a coordinate, and they report what
  is missing (`projection_report()`).

So the pipeline keeps Step 5 as the single structured step and the three products are code, not prompts. A
fourth prompt would add a place for invention, not a place for evidence.

The projections are deliberately shallow. The graph is `author → posted → post` plus `mentions_*` and
`uses_signifier`; adding inferred relations here would make every later analysis inherit an inference nobody
reviewed. Timelines take only dated entries; maps take only coordinate pairs, because a place *name* needs a
geocoder (the spatial module) and a name is a label, not a point.

## 5. What is not done here

- **No model is downloaded and no service is called** in this repository's tests. The adapters are exercised
  for their abstention paths; the real calls belong to a run with the instruments installed and enabled.
- **No codebook schema change.** The alias and hashtag lists are consumed through the mapping interface the
  codebook already provides; adding them to the dashboard is a Data Visualization change.
- **No geocoder call, no graph write, no timeline table.** Those are the projections' consumers, in the
  spatial and graph layers.

## Editing note

This document is edited collaboratively by the collective intelligence: an assemblage of Tomi Toivio
(tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.
