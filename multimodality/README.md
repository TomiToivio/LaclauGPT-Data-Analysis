# Multimodality

* Step 1 creates a transcript of the video with timestamps.
* Step 2 analyzes the entire video. Also provides timestamps.
* Step 3 analyzes frames extracted from the key timestamps.
* Step 4 summarizes the results of steps 1-3 and creates the final analysis.
* Step 5 converts the output to machine-readable JSON.

## Stage 1: Multimodality — theoretical and methodological foundations

LaclauGPT's Stage 1 is grounded in **multimodal social semiotics**, particularly the work of Gunther Kress and Theo van Leeuwen. Its purpose is to produce an evidence-rich textual representation and interpretation of communication across modes, not merely a speech transcript or a caption for a video. Speech, writing, images, music, gesture, spatial arrangement and editing are resources for making meaning in social contexts. Their combinations can produce meanings that none of the modes conveys alone.

The following four texts establish the general framework. Moreno Barreneche (2023) provides the existing political and populism-specific extension (see references below). The theoretical foundations documented here complement the currently human-owned prompts; they do not imply that every concept is already operationalized or empirically validated.

### 1. Kress (2010): Multimodality as a social semiotic theory

Kress treats communication as socially situated semiotic work. Sign-makers select and combine resources according to their interests, purposes, audiences and available material and cultural possibilities. Signs are motivated by the sign-maker's selection of an apt form, but their meaning is not mechanically determined by that form. A mode is a socially developed means of making meaning; its affordances depend both on its material properties and on its cultural history. Speech unfolds in time, whereas an image can present spatial relations simultaneously.

Design and orchestration explain how modes are selected and arranged into an ensemble. Readers/viewers also actively construct meanings; a text does not guarantee its reception. Moving between modes (transduction), such as describing an image in words, necessarily involves selection and possible loss of meaning. This is especially important when an LLM converts audiovisual evidence into prose.

**Application:** Steps 2–4 analyze the video as an ensemble rather than treating the transcript as the primary text. Preserve original evidence and locate interpretations in time; document what cannot be captured in a textual representation. See especially chapters 4–8.

### 2. Kress and van Leeuwen (2001): Multimodal discourse

The authors distinguish four interacting, non-hierarchical domains of communicative practice (chapters 1–5):

| Domain | Meaning-making focus | Stage 1 example |
| --- | --- | --- |
| Discourse | Socially situated versions of reality, including what is selected, excluded and evaluated | A video represents AI as an economic opportunity or a threat; describe the represented account without assigning a definitive Laclauian discourse |
| Design | Selection and arrangement of semiotic modes for a communicative situation | A speaker is juxtaposed with captions, graphics and music |
| Production | Material realization through media, tools and embodied practices | Vocal delivery, lighting, recording, editing and transitions |
| Distribution | Circulation and re-materialization through media and technologies | A short-form video, repost, watermark, or visible platform interface; distinguish known distribution facts from speculation |

Meaning can arise in each domain, not only in the verbal content. Mode and medium are analytically distinct: writing is a mode, while a screen is a material medium through which multiple modes can be realized.

**Application:** Step 2 records temporal organization and production choices; Step 4 relates the design and represented social world to the communicative context. Distribution analysis must be limited to available metadata and visible platform features, not inferred algorithmic reach or audience effects. The term discourse in this framework refers to socially constructed knowledge and must not be conflated with the full Laclauian concept used in Stage 2.

### 3. Van Leeuwen (2005): Introducing social semiotics

This book gives a practical analytic vocabulary extending beyond linguistic signs. Semiotic resources include socially meaningful actions, objects and material forms. Their semiotic potential is historically and culturally situated; a colour or gesture may have several possible meanings, depending on context and accompanying resources. Conventions, institutions and social practices shape how resources can be used and changed.

The book organizes analysis around semiotic principles (resources, change, rules and functions), dimensions of analysis (discourse, genre, style and modality), and multimodal cohesion (rhythm, composition, information linking and dialogue).

**Application:** In Steps 2–4, distinguish genre (socially organized communicative activity), style (ways of performing identity), and modality (how credibility or reality is represented, not whether a claim is factually true). Examine how rhythm, spatial composition, verbal–visual information linking and dialogic relations bind the ensemble together. For example, a caption may specify, supplement or contradict a spoken claim; a cut timed to music may emphasize a gesture. A resource's meaning must be supported by evidence and context rather than a universal sign dictionary. See chapters 1–12, particularly 5–12.

### 4. Kress and van Leeuwen (2006): Reading images

Visual design is analyzed through three interconnected meaning functions, informed by Hallidayan social semiotics:

| Function | Analytical resources | Stage 1 application |
| --- | --- | --- |
| Representational | Narrative action/reaction and vectors; conceptual classifications, part–whole and symbolic structures | Identify who/what is depicted, actions and relationships, and how groups or attributes are represented |
| Interactive | Gaze (demand/offer), shot distance, perspective and angle, visual modality | Describe how the image positions its viewer and depicts social distance, involvement, power or credibility |
| Compositional | Information value, salience and framing | Describe placement, prominence, visual separation or connection, contrast, typography and arrangement of overlays |

Visual modality concerns socially coded representations of reality, not an objective truth score. Colour, lighting, detail and perspective can serve different purposes under different conventions. The authors treat their visual grammar as provisional and culturally situated, not a universal decoding system. Do not equate eye contact with honesty, colour with a fixed political allegiance, or camera angle with actual power.

**Application:** Step 3 is the natural location for close visual analysis of frames and still images; Step 2 supplies temporal context, while Step 4 synthesizes the visual, verbal and other resources. See chapters 2–7 and 9.

### From multimodal evidence to political discourse analysis

The existing political extension draws on Moreno Barreneche (2023) to examine multimodal collective identification, representations of the people and political others, leadership, values, affects and political narratives. Stage 1 can identify potentially relevant demands, signifiers and boundaries, including negative evidence and non-populist alternatives. It should not determine a person's ideology from appearance or equate criticism of elites with populism.

Stage 2 (separate Laclauian discourse analysis) uses the Stage 1 output as evidence for deeper interpretation of articulations, equivalence and difference, antagonism, hegemony and signifiers. Stage 1's interpretive observations are provisional, not validated discourse-theoretical classifications. The social semiotic framework applies to political communication generally, including AI26 and FI27, as well as text-only and legacy ethnographic recordings with missing metadata.

### How the five existing steps implement Stage 1

| Step | Current role | Theoretical connection |
| --- | --- | --- |
| 1 — [Preprocessing](step_1_preprocess.py) | Extract available text, PDF text, metadata and transcripts; retain timestamp information where available | Preserve linguistic resources and source context without reducing the original ensemble to speech |
| 2 — [Whole-video analysis](step_2_video_analysis.py) | Chronological multimodal description and interpretation; suggests significant keyframe timestamps | Kress's orchestration; design and production; rhythm and intermodal cohesion |
| 3 — [Frame analysis](step_3_frame_analysis.py) | Analyze supplied still images or frames individually | Visual grammar: represented participants, interaction and composition |
| 4 — [Social semiotic synthesis](step_4_social_semiotics.py) | Integrate available text, metadata and video/frame results into an evidence-based political interpretation | Situated meaning-making across modes; genre, style, modality, cohesion and political identities |
| 5 — [Postprocessing](step_5_postprocess.py) | Convert the analysis into a minimal JSON envelope without new analysis | Preserve observations, interpretations, evidence and uncertainties for downstream analysis |

The original source media remains authoritative; text descriptions and model-generated timestamps are derived evidence. The pipeline does not establish actual author intent, audience reception or psychological states. Missing modalities, restricted records and unobservable details must remain explicitly missing rather than be invented.

## Proposed improvements (documentation only; not implemented)

The existing human-written prompts already require chronological analysis, cross-modal reinforcement and contradiction, visual composition, uncertainty and evidence, and defer comprehensive Laclauian analysis. The following are proposals for Tomi's review, not changes to the scientific core.

### System prompt proposals

- **[Step 2](system_prompts/step_2_video_analysis.md):** distinguish mode from medium and describe changes in rhythm, pace, speech prosody, music, silence and editing where accessible. Identify temporal intermodal relationships (reinforcement, elaboration, contradiction, juxtaposition) with timestamped examples and explicit unavailable modalities. Distinguish discourse, design, production and distribution without guessing circulation or author intentions.
- **[Step 3](system_prompts/step_3_frame_analysis.md):** make the three visual functions explicit. Describe narrative vectors and conceptual structures; viewer positioning through gaze, distance and angle; information value, salience and framing. Include visual modality cues and original-language visible text. Separate the visible feature from its possible social meaning, and offer alternatives when culturally ambiguous. Do not infer motion or sound from an isolated frame.
- **[Step 4](system_prompts/step_4_social_semiotics.md):** explicitly integrate genre, style, modality, rhythm, composition, information linking and dialogue. Document the possible selectivity of transduction, cross-modal contradictions and evidence inconsistent with the preferred interpretation. Separate observable features, contextual social-semiotic interpretations and candidates for Stage 2. Avoid universal symbol mappings or definitive populist/ideological classifications. Parameterize the current FI27/TikTok context for the actual study and media type only with human approval; text-only AI26 and metadata-poor EP24 should not be treated as Finnish election TikTok posts by default.
- **[Step 5](system_prompts/step_5_postprocess.md):** retain the strict no-new-analysis instruction. Prefer deterministic formatting if the approved contract remains a single verbatim analysis string; preserve quotations, timestamps and uncertainty exactly.

### Code proposals

Keep one readable standalone script per step, with small changes only after approval:

1. **Evidence and availability (Step 1):** retain original source identity, original-language transcript, raw ASR response when available, timestamp units and artifact references. Distinguish not supplied, inaccessible, not detected and failed. PDF text alone loses visual layout; retain page references and, where approved, render relevant PDF pages for Step 3 rather than assuming extraction preserves design.
2. **Keyframe handoff (Steps 2–3):** Step 2 currently returns suggested timestamps in Markdown; Step 3 dataset mode consumes staged images from the Step 1 results and does not pass their timestamp into its frame analyzer, unlike its manual CLI. Test a small explicit timestamp manifest (source identity, proposed timestamp, reason, actual extracted timestamp, frame reference); validate bounds against media duration and deduplicate, then extract frames locally from approved media and pass their actual timestamps. Include counterexamples and contextual frames where useful, not only politically salient moments. Never present model-suggested timestamps as verified extraction times.
3. **Evidence traceability (Steps 2–4):** use stable evidence identifiers for transcript spans, segments and frames, including provenance and exact/approximate timestamp status. In the synthesis, link each interpretation to the relevant evidence and preserve conflicting accounts rather than letting an LLM silently resolve them.
4. **Lossless formatting (Step 5):** the current parser checks that output is a JSON object; it does not itself enforce the single-field schema or exact equality with the input Markdown. Consider deterministic serialization of the approved envelope or validate both schema and verbatim equality. Preserve the canonical record and avoid introducing a parallel schema. Any structured ontology extension is a separate, versioned proposal.
5. **Validation:** use synthetic fixtures for text-only material, silent clips, missing metadata, contradictory subtitles/speech, isolated images, out-of-range keyframes and ambiguous symbols. Compare human-reviewed annotations with model output for evidence fidelity, temporal alignment, omission, unsupported inference and consistency across providers. Record model/prompt versions and hashes. No external API processing of restricted EP24 data; use approved local infrastructure.

**Synthetic example:** A speaker says AI will benefit everyone while a caption highlights job losses, and a cut reveals a worried-looking audience. Record the original wording, caption, timestamp, cut and visible expression. A possible interpretation is tension between optimistic speech and critical visual framing; the expression does not establish the audience's actual emotional state. A subsequent Laclauian analysis may examine how benefits and losses are articulated, but Stage 1 does not assign a discourse solely from this evidence.

## References

- Kress, G. (2010). *Multimodality: A Social Semiotic Approach to Contemporary Communication*. Routledge. ISBN 978-0-415-32061-0.
- Kress, G., & van Leeuwen, T. (2001). *Multimodal Discourse: The Modes and Media of Contemporary Communication*. Arnold. ISBN 0-340-60877-3.
- van Leeuwen, T. (2005). *Introducing Social Semiotics*. Routledge. ISBN 0-415-24944-9.
- Kress, G., & van Leeuwen, T. (2006). *Reading Images: The Grammar of Visual Design* (2nd ed.). Routledge. ISBN 978-0-415-31915-7.
- Moreno Barreneche, S. (2023). *The Social Semiotics of Populism*. Bloomsbury Academic. Particularly chapters 3–6 (existing political extension; not one of the four supplied texts).

## Incoming data format

See [INPUT_FORMAT.md](INPUT_FORMAT.md) and [input.schema.json](input.schema.json) for the minimal incoming handoff specification (#438). Existing CLI flags and EP24 pipelines are unchanged; adapters are future work.

## Step 1: local testing

Install just the Step 1 dependencies: `python -m pip install -r multimodality/requirements.txt`.

From the repository root, test text/PDF/metadata without a cloud key:

```sh
python multimodality/step_1_preprocess.py --text 'Example post' --pdf example.pdf --metadata metadata.json
```

All flags are optional and only provided modalities are processed. Images pass
through to the later image-analysis step; Step 1 does not analyze their contents.
These flags remain the local test interface; the incoming handoff is documented separately.

For public or synthetic media only, configure `DASHSCOPE_API_KEY` in your
environment, then run:

```sh
python multimodality/step_1_preprocess.py --media example.mp3
python multimodality/step_1_preprocess.py --media example.mp4
```

The native Fun-ASR file API accepts a reachable URL, not a local path. Local
media is uploaded to Qwen Cloud's model-bound temporary storage (48-hour
retention); an existing HTTPS URL can also be supplied. The original transcript
JSON is retained, including timestamps. No private EP24 material may be sent.
Set `QWEN_ASR_API_URL` to the regional native API base (defaults to Singapore)
and `QWEN_ASR_MODEL` to override the default `fun-asr`.

The default `sync` backend uses the DashScope-native synchronous endpoint
(`qwen-audio-3.0-asr-flash`), verified live on the Token Plan workspace with
speech-carrying WAV/MP3/MP4 media; media with no detectable speech is rejected
by the service with HTTP 400 and reported rather than treated as success.
`QWEN_ASR_BACKEND=async` selects the Fun-ASR flow named in the issue for
workspaces that expose `fun-asr`; the async API host is derived from the
configured workspace base URL unless `QWEN_ASR_API_URL` is set explicitly.

References: [Fun-ASR file transcription](https://docs.qwencloud.com/api-reference/speech-recognition/fun-asr-recording/restful-api/query-result),
[temporary upload API](https://docs.qwencloud.com/api-reference/more/upload-file-get-temporary-url).
PDF extraction uses the existing text layer only (no OCR).

The markdown document written by Step 1 (`--output preprocessed.md`) is the
readable input for the later steps; the incoming handoff schema is defined separately in [INPUT_FORMAT.md](INPUT_FORMAT.md).

## Running the pipeline as a human researcher

Run each standalone script from the repository root, and logs to **both** the console and a per-step file under
`data/multimodality/out/`:

```sh
python multimodality/step_1_preprocess.py --text "Example post"
```

Verbosity is `--log-level INFO` by default (raise it with `DEBUG`). The log
file is re-readable after the run, so a researcher can audit exactly what
happened without re-running anything.

### EP24 country datasets (one CSV row = one post)

Legacy EP24 dataframes are backed up under `data/ep24/` (gitignored, never
committed). They are one row per recorded post and are the test input for the
new module:

```sh
python multimodality/step_1_preprocess.py --csv data/ep24/fi_sample.csv --limit 5
```

The row's own columns become the post metadata and its `whisper_transcript`
becomes the main text; `--limit` keeps runs small. Media is resolved from the
legacy scratch path and downloaded from CSC Allas (bucket `EP2024_Mobile`,
see below). Use `--no-fetch-media` to skip downloads, `--no-save` to skip the
result stores, and `--output-dir` to redirect per-post outputs.

## Data storage, backup and output options

The pipeline supports three storage layers, in this order:

1. **MongoDB (default).** Distributed MongoDB is the canonical research store.
   Set `LACLAUGPT_MONGODB_URI` (and optionally `LACLAUGPT_MONGODB_DB`); one
   collection per step (`social_semiotics_<step>`).
2. **SQLite3 (backup + fallback).** Always written as a local backup; used
   automatically as the primary store when MongoDB is unreachable. One table,
   `step_results`, keyed by `(step, source_id)`. Default file:
   `data/multimodality/social_semiotics.sqlite3` (gitignored).
3. **CSV (import/export and intermediate).** Every step exports
   `data/multimodality/out/step_<n>_results.csv`, readable in Excel/pandas and
   re-importable for testing or to feed one step's output into the next.

Select the mode with `LACLAUGPT_SOCIAL_SEMIOTICS_STORAGE=mongo|sqlite|none`
(`none` = CSV only). Paths are configurable via
`LACLAUGPT_SOCIAL_SEMIOTICS_SQLITE` and `LACLAUGPT_SOCIAL_SEMIOTICS_OUT`.
A database failure degrades to SQLite; it never stops the pipeline.

### Module-level MongoDB naming, processing state and handoff (issue #436)

Beyond the per-step working records above, the module provides the cross-module
record contract asked for by the issue: one collection per project, source type
and module, named per the shared source-record contract in #438:

```text
laclaugpt_<project_id>_<source_type>_<module>
```

Project IDs and source types are lowercased even when the record carries an
uppercase project id (`EP24` → `ep24`). Metadata-free digital ethnography
recordings (the EP24 exception) have no known platform, so they use the
documented neutral routing label `ethnography` instead of invented metadata.
The module name for this pipeline is `data_analysis`; the handoff target is
`data_visualization`.

Every record entering a module's collection is initialised with:

| Field | Initial value |
|---|---|
| `source_processing_status` | `"new"` |
| `source_processing_ready` | `false` |
| `source_processing_exported` | `false` |

Records move to the next module only when `ready` is true and not yet
`exported`. The transfer (`storage.handoff_ready_records`, built on
`storage.ModuleStore`) is idempotent: upserts key on `source_url` (or the
stable local identity when a metadata-free recording has no URL), preserves
source fields, researcher notes and accumulated analysis results, gives the
destination a fresh module-local processing state only when it has never seen
the record, and marks the source exported only after the destination write
succeeded. A failed transfer leaves the source unexported and retryable, and
retrying never resets progress already made in the destination. Data
Visualization is the final module and is not marked exported merely because it
is displayed. Unit tests for the contract live in
`tests/test_multimodality_module_handoff.py` and run without a live MongoDB
(fake collection), so CI never depends on a mongod.

## Media download from CSC Allas

Legacy rows carry CSC scratch paths such as
`/scratch/project_<id>/MobileBackup/Finland/FI3/.../part_14.mp4`. The archive
copy lives in Allas bucket `EP2024_Mobile` with the `MobileBackup/` prefix
dropped. Downloads use `rclone copyto` through the `s3allas` remote
(configured via `RCLONE_CONFIG`, default `~/rclone-visible.conf` when present,
because the snap build cannot read hidden files). Override the remote and
bucket with `LACLAUGPT_ALLAS_REMOTE` and `LACLAUGPT_ALLAS_BUCKET`; a custom
`LACLAUGPT_ALLAS_FETCH_COMMAND` with `{object}`/`{destination}` is still
supported. Files are cached under `Allas/_cache/` by a hash of the object key,
so re-runs do not download twice.

## Researcher workflow — one script per step, data gated

Each step is a standalone script you run from the repository root
against the previous step's saved results. Step 1 converts a dataset CSV into
per-post directories; Steps 2–5 read those directories and write their own
documents plus `step_<n>_results.csv` and SQLite rows:

```sh
python multimodality/step_1_preprocess.py --csv data/ep24/fi_sample.csv --limit 5
python multimodality/step_2_video_analysis.py --dataset data/multimodality/out/step_1_results.csv
python multimodality/step_3_frame_analysis.py   --dataset data/multimodality/out/step_1_results.csv
python multimodality/step_4_social_semiotics.py --dataset data/multimodality/out/step_1_results.csv
python multimodality/step_5_postprocess.py      --dataset data/multimodality/out/step_4_results.csv
```

`--dataset` defaults are inferred (`data/multimodality/out/step_…_results.csv`);
`--posts-dir`, `--limit` and all earlier flags remain as overrides. From inside
the repository root, simply:

```sh
python multimodality/step_1_preprocess.py --csv data/ep24/fi_sample.csv --limit 5
python multimodality/step_2_video_analysis.py
python multimodality/step_3_frame_analysis.py
python multimodality/step_4_social_semiotics.py
python multimodality/step_5_postprocess.py
```

**Restricted data gate.** EP24 research material must not leave the protected
environment for external model APIs. By default the dataset mode never calls an
external ASR: Step 1 preserves the CSV's legacy Whisper transcript and Steps 2–5
skip restricted rows (logged and counted as `skipped_restricted`). Pass
`--allow-cloud` only when you run on approved infrastructure with
public/synthetic material. Skips are never silent.

Environment defaults: `LACLAUGPT_SOCSEM_DATASET_CSV` (default
`data/ep24/fi_sample.csv`), `LACLAUGPT_SOCSEM_COUNTRY`, `LACLAUGPT_SOCSEM_LIMIT`.

## Research data is never committed

`data/` (legacy EP24 country dataframes), `Allas/` (downloaded media),
`data/multimodality/out/` (per-post documents, logs, CSV exports) and the SQLite
file are all in `.gitignore`. The public repository contains code and
documentation only.

## Step 2: whole-video analysis (local testing)

```sh
python multimodality/step_2_video_analysis.py --video clip.mp4 \
    --transcript preprocessed.md --metadata post.json --text "main text" \
    --output video-analysis.md
```

Sends the video to Qwen Cloud as a base64 `video_url` data URI (model default
`qwen3.8-flash`, override with `LACLAUGPT_QWENCLOUD_CHAT_MODEL` or `--model`),
using the human-written Step 2 system prompt verbatim. Skipped cleanly when no
video is supplied.

## Step 3: image/frame analysis (local testing)

```sh
python multimodality/step_3_frame_analysis.py \
    --image frame1.png --image frame2.jpg \
    --timestamp 00:00:01.000 --timestamp 00:00:02.000 \
    --metadata post.json --output frame-analysis.md
```

Each image is analysed individually with the human-written Step 3 system
prompt. Skipped cleanly when no images are supplied.

## Step 4: social semiotics synthesis (local testing)

```sh
python multimodality/step_4_social_semiotics.py \
    --text "main text" --metadata post.json --transcript preprocessed.md \
    --video-analysis video-analysis.md --frame-analysis frame-analysis.md \
    --output social-semiotics.md
```

Synthesizes the applicable preceding results into a readable Multimodal Social
Semiotic Analysis of Populism, preserving the human-written Step 4 system
prompt verbatim. Text-only material is fully supported.

## Step 5: postprocess to structured output (local testing)

```sh
python multimodality/step_5_postprocess.py \
    --analysis social-semiotics.md --output postprocessed.json
```

Uses a smaller model (default `qwen3.6-flash`; override with
`LACLAUGPT_QWENCLOUD_POSTPROCESS_MODEL`; the exact model is selectable later
per the issue) to convert the readable analysis into a minimal JSON envelope
holding the full analysis verbatim under `analysis`. The host copies `analysis` verbatim and rejects malformed envelopes. No analytical
categories are invented. For evidence-linked output, supply a trusted JSON
manifest containing `assets` and `evidence` (the #783 contract):

```sh
python multimodality/step_5_postprocess.py --analysis social-semiotics.md \
    --manifest evidence-manifest.json --output postprocessed.json --no-save
```

Dataset mode automatically uses `evidence-manifest.json` in each post directory
when present. The host retains the manifest and original prose; the model only
serializes observations, readings, limitations and unmapped statements. Output
uses `stage1.multimodal/1`; invalid IDs, links and timing fail before writing.
Without a manifest the legacy envelope remains unchanged. Steps 1–4 do not yet
produce the evidence manifest automatically; do not treat legacy output as an
evidence graph.
