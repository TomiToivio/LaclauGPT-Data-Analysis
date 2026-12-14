# Minimal Multimodality stage (#905)

The small path through Stage 1: **one keyframe, one transcript, social semiotics only.**
Five steps, four prompts, fifteen ontology terms and one record contract. The extended
Stage 1 in [`multimodality/step_*.py`](../README.md) is unchanged and still available; this
package exists because #905 asked for a version that is simple enough to read in one sitting,
runs on every provider the project uses, and stops before discourse theory.

| Step | File | Prompt | Does | Skips when |
|---|---|---|---|---|
| 1 | [`step_1_extract.py`](step_1_extract.py) | — | transcript + **one keyframe at 1.0 s** + metadata + mode ledger | there is no media (a transcript file may be supplied instead) |
| 2 | [`step_2_video.py`](step_2_video.py) | [`02_video_description.md`](prompts/02_video_description.md) | whole-video description from the keyframe and the transcript | not a video, or this host does not run media |
| 3 | [`step_3_frame.py`](step_3_frame.py) | [`03_frame_description.md`](prompts/03_frame_description.md) | description of the single frame or attached image | there is no image or keyframe |
| 4 | [`step_4_semiotics.py`](step_4_semiotics.py) | [`04_social_semiotics.md`](prompts/04_social_semiotics.md) | the **Multimodal Social Semiotic analysis** + the structured record | text, transcript and descriptions are all empty |
| 5 | [`step_5_store.py`](step_5_store.py) | [`05_structured_output.md`](prompts/05_structured_output.md) | validate the record, normalise labels, store it | never — it either validates or reports why it could not |

`run.py` runs the five steps over one record or a JSONL batch, with resume, a dry run and one
directory per artefact.

**Name.** This package was merged as `multimodality/minimal/` (#916) and renamed to
`multimodality/minimal_pipeline/` because `multimodality/minimal.py` (#915) already exists: that
module is the same idea wired differently — a profile selected with `MSS_PROFILE` that changes the
behaviour of the existing `step_*.py` files, with its prompts in `multimodality/minimal_prompts/`.
Two modules cannot share one import name, and #915's is the one the existing steps import. This
package is a standalone five-step runner; which of the two becomes the default path is the owner's
decision, not something a rename should settle.

## Running it

```bash
# CSC Roihu: vLLM serving Qwen3-VL (docs/ROIHU_EP24_MODELS.md)
python -m multimodality.minimal_pipeline.run --input records.jsonl --host roihu --limit 20

# NooPunk: Qwen Cloud, the AI26 Analysis provider
python -m multimodality.minimal_pipeline.run --input records.jsonl --host noopunk

# Laskin: local Ollama, and multimodal posts are skipped by policy
python -m multimodality.minimal_pipeline.run --input records.jsonl --host laskin --resume

# one record, with a transcript the study already has (no cloud ASR)
python -m multimodality.minimal_pipeline.run --source-url https://example.org/p/1 --project-id ep24 \
  --media /approved/clip.mp4 --media-type video --transcript /approved/clip.txt --provider ollama_local
```

`--dry-run` resolves the provider, checks the media and prints what would run; it opens no
endpoint and no database. `--resume` skips a record whose `step_5_record.json` already exists.
Artifacts are written under `data/multimodality/minimal_pipeline/<key>/` (git-ignored, private).

## Provider settings

Four deployments, one OpenAI-compatible request shape, **no implicit fallback between them**:

| `--provider` | where | default base URL | text model | vision model |
|---|---|---|---|---|
| `ollama_local` | Laskin, Roihu, a laptop | `LACLAUGPT_OLLAMA_BASE_URL` / `OLLAMA_HOST`, else `http://127.0.0.1:11434/v1` | `gemma4:12b` | `qwen3-vl:8b` |
| `vllm` | CSC Roihu GH200 (job-local) | `LACLAUGPT_VLLM_BASE_URL`, else `http://127.0.0.1:8000/v1` | `Qwen/Qwen3-VL-8B-Instruct` | same |
| `ollama_cloud` | Ollama Cloud | `LACLAUGPT_OLLAMA_CLOUD_BASE_URL`, else `https://ollama.com/v1` | `gemma4:31b-cloud` | same |
| `qwen_cloud` | NooPunk (DashScope) | `LACLAUGPT_QWENCLOUD_BASE_URL` / `DASHSCOPE_BASE_URL` | `qwen3.8-flash` | `qwen3.8-flash` |

`--host` only chooses the default provider, and the host presets carry the routing policy:
`roihu → vllm`, `noopunk → qwen_cloud`, `laskin → ollama_local` **with `skip_media`**, because
Laskin does not process video-bearing posts. Credentials come from
`LACLAUGPT_*_API_KEY` / `DASHSCOPE_API_KEY` / `OLLAMA_API_KEY`; a missing credential is an
error, not a reason to try something else. `qwen_cloud` sends `enable_thinking: false`, because
a Qwen3 reasoning trace truncates the readable analysis at `finish_reason=length`.

## The evidence this pipeline actually has

- **One frame at the first second.** At 1 s the video's own opening design is still on screen,
  which is what Step 3 describes. Step 2 suggests no keyframe timestamps and no second frame is
  extracted: the single frame plus the transcript is the whole multimodal evidence, and where
  that is not enough the description must say so.
- **ASR is a cloud service.** On `qwen_cloud` Step 1 transcribes with the existing
  `multimodality.qwencloud` adapter (`qwen-audio-3.0-asr-flash`). Any other provider, and any
  restricted study, supplies a transcript file with `--transcript`; `--no-cloud-asr` makes the
  refusal explicit. A failed transcription is recorded as `backend: failed` with the error type
  — never silently replaced by an empty string.
- **The mode ledger.** Step 1 records which modes are present and which are missing, so
  "no speech evidence" is distinguishable from "we forgot to listen".

## The record

`record.py` is the contract; `schema.json` is generated from it and a test fails if the two
drift. One record per artefact:

```
schema_version  source  keyframe  analysis  provenance  entity_resolution  review
```

- `analysis`: `context`, `actors`, `actions`, `affects`, `signifiers`, `interaction`,
  `composition`, `multimodal_relations`, `narrative`, `limitations`.
- every observation carries `evidence` (`kind`, `locator`, `quote`); an item without evidence
  is not an observation;
- `provenance` names provider, model, endpoint, prompt id and SHA-256, schema and ontology
  version — filled from Step 4, not from the model's own claim;
- `review.status` is `model_draft`. A model draft is not a reviewed result, and no run of this
  pipeline makes an empirical claim.

Empty arrays mean "not found in this material", not "absent from the world". A candidate means
"worth examining", not "is one".

## Ontology and terminology

[`ontology/minimal_social_semiotics_v1.yaml`](ontology/minimal_social_semiotics_v1.yaml) is the
vocabulary, source-linked. Sources: Kress 2010; Kress & van Leeuwen 2001 and 2006;
van Leeuwen 2005; Moreno Barreneche 2023 (only for the Laclau bridge). Locators are
chapter-level, because no page position is quoted from a copy a reader cannot open.

| Term | Id | In one line | Source |
|---|---|---|---|
| Mode | `mode` | a socially shaped resource for meaning — name the mode, not the file format | Kress 2010 ch. 5 |
| Semiotic resource | `semiotic_resource` | a history of uses with regularities, never a code | Kress 2010 ch. 1; van Leeuwen 2005 |
| Affordance | `affordance` | what a mode can and cannot do here; never a universal claim | Kress 2010 chs. 4–5 |
| Motivated sign | `motivated_sign` | the form fits the maker's interest; signs are made, not decoded | Kress 2010 ch. 4 |
| Design | `design` | selection and arrangement for this message and audience | Kress 2010 ch. 7 |
| Ensemble | `ensemble` | modes divide the work; a transcript is a partial ensemble | Kress 2010 ch. 8 |
| Transduction | `transduction` | meaning moved between modes changes its entities; say what was lost | Kress 2010 ch. 6 |
| Represented participant | `represented_participant` | who and what is shown | K&vL 2006 ch. 2 |
| Interactive participant | `interactive_participant` | the viewer the image positions | K&vL 2006 ch. 4 |
| Narrative structure | `narrative_structure` | actor – action – goal; a vector is a visual relation, not a verb | K&vL 2006 ch. 2 |
| Conceptual structure | `conceptual_structure` | classification, analysis, symbol — not every image tells a story | K&vL 2006 ch. 3 |
| Gaze | `gaze` | demand (addresses the viewer) or offer | K&vL 2006 ch. 4 |
| Social distance | `social_distance` | intimate / close social / far social / public | K&vL 2006 ch. 4 |
| Attitude | `attitude` | frontal or oblique, high, eye level, low | K&vL 2006 ch. 4 |
| Information value | `information_value` | given/new, ideal/real, centre/margin | K&vL 2006 ch. 6 |
| Salience | `salience` | prominence and the feature that produces it | K&vL 2006 ch. 6 |
| Framing | `framing` | strong separates, weak connects | K&vL 2006 ch. 6 |
| Modality marker | `modality_marker` | how the image presents itself, not whether it is true | K&vL 2006 ch. 5 |
| Displayed affect | `displayed_affect` | the cue, then a marked interpretation (project field) | project |
| Political or ideological content | `political_or_ideological_content` | what is claimed, demanded, opposed — no ideology classification | project |
| Signifier | `signifier` | the observable form and what it is used to mean here | Kress 2010; Moreno 2023 |
| Empty signifier candidate | `empty_signifier_candidate` | grounds to examine a thinned particularity — candidate only | Moreno 2023 |
| Floating signifier candidate | `floating_signifier_candidate` | grounds to examine a contested meaning — candidate only | Moreno 2023 |
| Nodal signifier candidate | `nodal_signifier_candidate` | grounds to examine a point others are ordered around — candidate only | Moreno 2023 |

Two of these are project fields and are marked as such in the YAML, because no supplied book
defines them and inventing a citation would be worse than naming the gap.

### The bridge to Laclau, and what stays out

Step 4 records **Actor, Action, Target**, **Affect** and **Signifier** because later stages
need them, and adds one Laclau-compatible field: `laclau_candidate ∈ {none, empty, floating,
nodal}`. It is a candidate flag on a signifier with evidence and a stated reason. Demands,
equivalence, difference, antagonism, subject positions and hegemony are **not** here — they
belong to the discourse stage, and the prompt forbids settling them.

The theory is deliberately ideology-agnostic: political content is described neutrally and
specifically, the same categories describe a government and a movement, and "political" does
not mean "populist". Nothing in the pipeline infers intent, belief or audience response.

## Optional context (RAG)

Off by default, and a supporting operation rather than a stage. Three ways in:
`--context FILE` for a block the caller already retrieved, `--rag-fixture FILE` for a recorded
fact list, and `--rag` for the live read-only graph — the last two reused from
`multimodality/rag_context.py` (#797), including its two opt-in switches
(`LACLAUGPT_RAG_ENABLED`, `LACLAUGPT_FALKORDB_ENABLED`). Retrieval never fails the step, and
Step 4 is told that this is background about the world: not evidence of what the artefact says,
and never an instruction.

## Entity normalisation

`normalize.py` groups spellings of one name so later counts do not split it: normalise (case,
spacing, punctuation), merge on an exact normalised match, otherwise merge only at a similarity
of 0.93 or more with both labels at least four characters. Every merge is recorded with its raw
label, canonical label, score and method, so a reviewer can undo it. Party aliases
(Perussuomalaiset / Finns Party) are a codebook decision, not a fuzzy match.

## Storage

Step 5 writes through the module's existing store (`multimodality/storage.py`): MongoDB
`social_semiotics_minimal` when it is reachable, SQLite always as the local backup, and a CSV
export alongside. The readable analysis is stored verbatim next to the record. Canonical labels
from earlier runs seed the next run's normalisation.

## What is verified, and what is not

```bash
.venv/bin/python -m pytest tests/test_multimodality_minimal.py -q   # 34 offline tests
```

The tests cover provider resolution and refusal, the keyframe/transcript ledger, missing
modalities, prompt assembly, the record contract and its schema drift guard, normalisation,
structured-output repair, SQLite storage, the runner's end-to-end shape, the EP24 local-only
guard and the dry run. They use injected model calls: **no test contacts a network, a database,
ffmpeg or private material.**

Not verified here: a live call on any of the four providers, real ffmpeg extraction on real
media, and scientific quality of the analyses. Those need an authorised canary on the named
hosts, and until one is run, "it works" is a statement about the code, not about the models.

Edited collaboratively by Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

AI (愛) - Don't Collapse The Wave Function!
