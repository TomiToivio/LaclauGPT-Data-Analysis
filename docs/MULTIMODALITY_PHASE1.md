# Phase 1: Multimodality — how the stages work (#228)

Status: **proposed for the owner's review**, 2026-12-08. Nothing here changes Steps 1–7 of the
TOMI-LOCKED pipeline, and no existing system prompt is rewritten. This document describes the
Phase 1 multimodality kit: ontology, codebook, four stages, structured output, storage, and how to
try it on real multimodal data.

## The pipeline

```text
artefact (video | audio | image) + transcript + metadata
   │
   ├─ Stage 1  multimodal transcription .......... four fields per time-aligned segment
   ├─ Stage 2  actors, actions, affects, interactions
   ├─ Stage 3  semiotic resources, signifiers, composition, interaction structure
   └─ Stage 4  multimodal discourse: discourse, genre, style, design, transduction
   │
   ▼
one JSON record  ── validated against multimodality/schemas/mm_analysis_v1.json
   │
   ├─ MongoDB   one document per analysis (`multimodal_analyses`, _id = analysis_id)
   └─ FalkorDB  Analysis / Artefact / Segment / Participant / SemioticResource / Mode / Discourse / Genre
```

Each stage consumes the previous one. Stage 1 is description, Stage 4 is interpretation, and the
record marks which is which: every item carries `evidence`, `confidence`, and — where a judgement is
involved — `epistemic_type`.

## Files

| What | Where |
|---|---|
| Ontology (terms, definitions, sources, evidence requirements, relations) | `multimodality/ontology/multimodal_social_semiotics_v1.yaml` |
| Codebook (analysable value sets, evidence rules, memory-seed candidates) | `codebooks/public/multimodal_semiotics_v1.yaml` |
| Stage prompts | `multimodality/system_prompts/mm_stage{1..4}_*.md` |
| Structured output schema | `multimodality/schemas/mm_analysis_v1.json` |
| Storage mapping (code) | `multimodality/mm_store.py` |
| Graph schema (constraints + MERGE templates) | `multimodality/storage/falkordb/mm_graph_v1.cypher` |
| Synthetic end-to-end example | `tests/fixtures/mm_analysis_synthetic_v1.json` |
| Tests | `tests/test_issue_228_phase1_multimodality.py` |

## Terminology, and why it changed

The four tasks were named in prose; the sources require more precise terms. Each change is a
constraint on coding, not a preference.

| Ordinary term | Term used here | Why |
|---|---|---|
| "audio description / captioning" | **multimodal transcription**, four fields per segment (Taylor 2003, adapted) | a single prose description loses the alignment between picture, action, sound and text that makes evidence locatable |
| "text of the video" | **modal ensemble** (Kress 2010, ch. 3) | a transcript is one mode; calling it "the text" hides which modes are missing and licenses claims about material never analysed |
| "visual grammar / rules" | **semiotic resource** with regularities (Kress 2010, ch. 1) | Kress rejects "grammar": resources have regularities, not rules, so unusual use is data rather than error |
| "format / medium / channel" | **mode** (Kress 2010, ch. 5) | a file format is not a mode; a TikTok video realises several modes at once |
| "translation between media" | **transduction** (Kress 2010, ch. 6) | transduction re-articulates meaning into the entities of the new mode and must say what the change lost |
| "sentiment / emotion detection" | **displayed affect** | the record holds emotion *made observable in the material*; a felt emotion, a public mood or a sentiment score is not observable in an artefact |
| "theme / topic" | **multimodal discourse** (Kress & van Leeuwen 2001) | a discourse is a socially situated knowledge about reality, realised multimodally; a topic label is not a discourse |
| "scene description" | **narrative vs conceptual representation** (Kress & van Leeuwen 2006) | the distinction decides whether a depiction is action (vector) or classification (taxonomy, symbol) |
| "composition" | **information value, salience, framing** | three separate judgements that are usually collapsed into one word and then confused |

Two terms are explicitly marked as **political extension** (`people_collective_subject`,
`antagonistic_frontier`, `demand`): they come from the populism literature (Moreno Barreneche 2023,
chs. 3–6) and are optional. Page-level verification of that attribution is pending, and the ontology
says so rather than implying it has been checked.

## Evidence rules (violations make a record invalid)

1. A locator for every item: `segment` with start/end, `frame` with an index, or `artefact`.
2. The mode(s) through which the feature is realised.
3. Confidence: low / medium / high.
4. `epistemic_type` where a judgement is involved: `observation` or `interpretation`.
5. No inference of audience response, belief or intention.
6. No emotion word without a described cue.
7. No term carried across modes (Kress 2010, ch. 6, "naming").

## Storage

**MongoDB** — collection `multimodal_analyses`, `_id = analysis_id`, four stages as sub-documents,
provenance (model, prompt version, ontology version, codebook id/version, created_at) and review
status (`model_draft` until a researcher promotes it). Re-storing the same analysis upserts.
Indexes: `source.record_id`, `review.status`.

**FalkorDB** — graph `multimodal`, eight node labels and eight relationship types, written by
`mm_store.to_graph()` and parameterised by the MERGE templates in `mm_graph_v1.cypher`. Only
traversable things become nodes; the prose stays in Mongo. The graph is an index over the analysis,
never its archive.

Two read patterns the mapping exists for:

```cypher
// which artefacts articulate a discourse
MATCH (a:Analysis)-[:ARTICULATES]->(d:Discourse {label: $label})
MATCH (a)-[:DESCRIBES]->(art:Artefact) RETURN art.record_id;

// where a signifier occurs, and in which mode
MATCH (sr:SemioticResource {signifier: $signifier})-[:IN_MODE]->(m:Mode)
RETURN sr.resource_id, m.name;
```

## Testing it on real multimodal data

```bash
# 1. validate the contract itself (no network, no model)
python -m pytest tests/test_issue_228_phase1_multimodality.py -q

# 2. run one artefact through Stage 1 with the Qwen endpoint (credentials from the environment)
QWEN_ASR_BACKEND=sync python multimodality/step_2_video_analysis.py \
    --video clip.mp4 --transcript preprocessed.md --metadata post.json --output stage2.md

# 3. validate any stage output before it is stored
python - <<'PY'
import json, jsonschema
schema = json.load(open("multimodality/schemas/mm_analysis_v1.json"))
jsonschema.validate(json.load(open("stage_output.json")), schema)
PY
```

The synthetic fixture `tests/fixtures/mm_analysis_synthetic_v1.json` is a complete record — three
segments, two participants, two affect items, three semiotic resources, a discourse, a genre, a style
and a populist extension — so the schema, the store mapper and the graph mapping can be exercised
without any real material.

## What Phase 1 deliberately does not do

- It does not define discourse-theoretical terms (articulation, chains of equivalence, nodal points,
  hegemony). Those belong to a later analytical step, and Stage 4's prompt forbids importing them.
- It does not seed memory entries. The codebook lists `memory_seed_candidates` with proposed kinds
  instead, because promoting a semiotic category into a memory object is the owner's decision.
- It does not modify `step_1`–`step_5`. Their prompts stay as they are; the four new prompts are
  additions for the stages above them.
- It does not claim the political-extension terms are page-verified. The ontology marks them.

## Live verification, 2026-12-08 (first run of the kit)

Not a plan: the four stages were exercised against a real artefact the day the kit was written.
The artefact was a synthetic 8-second MP4 (`ffmpeg` `testsrc2` + a 440 Hz sine tone) — deliberately
contentless, because a test pattern is the hardest case for a prompt that must not invent people.

| Run | Result |
|---|---|
| Stage 1 (transcription) | **validated** — 8 time-aligned segments, all intervals ordered, colour bars and the timestamp overlay described, "no visible people and no one addresses the camera" stated explicitly |
| Stage 2, first attempt | **rejected** — the model invented its own key names (`actions`, `affect`) and added summary `evidence`/`confidence` objects |
| Stage 2, second attempt | **rejected** — correct keys, but it classified the sine tone as a participant (`kind: "sound"`) |
| Stage 2, third attempt (after the prompt gained an explicit JSON skeleton and the rule that a sound is not a participant) | **validated** — `participants: 0` (correct: a test pattern depicts nobody), 4 actions/events, 1 affect item |

Two things this establishes. First, the schema does its job: a model that drifts from the contract is
stopped before the record is stored, and the raw reply is kept next to the failure for inspection.
Second, prompts that describe the required keys in prose are not enough — both rejected runs named
the right concepts and the wrong keys. The skeletons in Stages 1, 2 and 3 exist because of this run.

What it does not establish: nothing here was sent to Mongo or FalkorDB, no stage was run on real
research material, and Stage 3–4 were not exercised live. The chain Stage 1 → Stage 2 is verified;
Stage 3 → 4 is covered by the schema and the synthetic fixture only.
