# AI26 TikTok + Gwen Cloud Stage 1 smoke test (#178)

**Status: verified live 2026-12-08 through Step 1; Step 2 is blocked on a measured payload
limit.** A real video is now captured, archived, linked and transcribed end to end (see
"Verified live" below). The remaining manual gate for Tomi is Step 2 onward.

## What is already verified

- `@minjakoskela` is a public TikTok profile: **12,900 followers, 228 videos** (public page,
  2026-12-07).
- Gwen Cloud (Qwen Cloud) credentials, text and video endpoint:
  - `qwen3.8-flash` text call returned `OK`;
  - `qwen3.8-flash` video call on a synthetic 2-second red MP4 returned `Red`;
  - a 60 s 16 kHz mono WAV transcribed correctly; a 5-minute WAV is refused with HTTP 400
    (see Step 1 below, and the span splitting that fixes it).
- MongoDB holds **340 AI26 TikTok records**. `ai26_tiktok_multimodal_test` now contains the
  smoke records and **one record carries a verified `object_ref`**.
- The running `ai26-capture.service` is the **text-only** profile
  (`ai26_tiktok_pilot: false`, `media_captures: 0`). The pilot needs the separate launcher
  below.

## Verified live on NooPunk, 2026-12-08

| stage | result |
|---|---|
| capture (local-media pilot, 8765) | `media_captures=2 media_linked=2 media_rejected=0` |
| bytes | `media/captured/736a48d7….mp4`, 16,781,305 B, `sha256 736a48d7…` |
| stream | `ffprobe`: h264 576×748 + aac, **310.28 s** |
| record link | `content.media_references[0].object_ref` set, `download_status: completed` |
| media state | one `ai26__media` row `verified` |
| selection | `prepare_tiktok_manifest.py` selected exactly that record, 310.28 s |
| Step 1 (ASR) | three spans, 1.46 s → 308.09 s, coherent Finnish transcript, 44 s wall |
| Step 2 (video) | **fails**: `invalid_parameter_error: Download multimodal file timed out` |

Attribution note, learned the hard way: TikTok signs the play address per page render and its
CDN answers from a **different path** than the page state holds, so a captured file can only be
linked through the page URL it was requested from. Capture from the single-video page, not from
a profile feed — a feed page is deliberately left unlinked rather than guessed.

## Scope and safety

- No cron, no unattended batch, no Laskin/Roihu deployment, no discourse analysis.
- `--no-save` keeps the manual steps out of production result stores.
- Test results go to `multimodality_ai26_test_results` only if the optional bounded runner
  is used; the manual commands below write only local files.
- Never commit `data/`, manifests, logs, API keys or source text.
- The pilot is a bounded technical sample, not a probability sample. It must not assign
  ideological labels to accounts.

## Files

- `tools/prepare_tiktok_manifest.py` — read-only Mongo selection, Allas download, video
  probe, private manifest/report/metadata bundles.
- `multimodality/run_pipeline.py` — optional bounded runner with `--dry-run`, `--resume`
  and an isolated test collection.
- `scripts/start_ai26_tiktok_test.sh` (Data Collection) — launches the pilot backend on
  loopback with the private study config; never prints credentials.
- `data/config/ai26-tiktok-test.yaml` (private) — enables TikTok for the smoke sample,
  starting with `@minjakoskela`.

## 0. Environment and API check

```sh
cd ~/repos/LaclauGPT-Data-Analysis
set -a; . ~/.hermes/.env; set +a
PYTHONPATH=. .venv/bin/python - <<'PY'
from multimodality.qwencloud import chat_text
print(chat_text("You are a test probe.", "Reply with exactly OK."))
PY
```

Expected: `OK`.

Synthetic video check (public/synthetic media only):

```sh
FFMPEG=$HOME/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin/ffmpeg
"$FFMPEG" -nostdin -v error -f lavfi -i color=c=red:s=320x240:d=2 \
  -pix_fmt yuv420p -y /tmp/ai26_synthetic_red.mp4
PYTHONPATH=. .venv/bin/python - <<'PY'
from multimodality.qwencloud import chat_video
print(chat_video("/tmp/ai26_synthetic_red.mp4",
                 system_prompt="You are a test probe.",
                 user_prompt="What is the dominant colour? Answer with one word."))
PY
```

Expected: `Red`. If either call fails, stop and fix the API config before collecting.

## 1. Current Mongo state (read-only)

```sh
set -a; . ~/repos/LaclauGPT-Data-Collection/data/config/fi27-noopunk.env; set +a
PYTHONPATH=. .venv/bin/python - <<'PY'
import os
from pymongo import MongoClient
db = MongoClient(os.environ["LACLAUGPT_MONGODB_URI"])[
    os.environ.get("LACLAUGPT_MONGODB_DATABASE", "spectacleScraper")]
c = db["ai26__records"]
print("ai26 tiktok:", c.count_documents({"source.platform": "tiktok"}))
print("pilot rows:", c.count_documents({"collection_id": "ai26_tiktok_multimodal_test"}))
print("approved video refs:", c.count_documents(
    {"source.platform": "tiktok", "content.media_references.object_ref": {"$ne": ""}}))
print("media states:", list(db["ai26__media"].aggregate(
    [{"$group": {"_id": "$status", "n": {"$sum": 1}}}])))
PY
```

Expected before the pilot: `332`, `0`, `0`, `[]`. After a successful pilot capture, the
last three must be non-zero before continuing.

## 2. Start the bounded pilot capture (manual, reversible)

The Firefox add-on defaults to `127.0.0.1:8765`, so the text-only service must be stopped
first. Restore it immediately after the capture.

```sh
systemctl --user stop ai26-capture.service
cd ~/repos/LaclauGPT-Data-Collection
bash scripts/start_ai26_tiktok_test.sh
```

The launcher prints the study, data root, port and bucket, then waits for `/status` and
`/tour`. In the AI26 Firefox profile:

1. Confirm the temporary add-on is loaded and enabled (`about:debugging` → This Firefox).
2. Open `https://www.tiktok.com/@minjakoskela`.
3. Play **one** video, let it buffer, then stop. Do not scroll the whole profile.
4. In another terminal:

```sh
curl -s http://127.0.0.1:8765/status | python3 -m json.tool | \
  grep -E 'ai26_tiktok_pilot|media_capture_backend|media_captures|media_linked|study'
```

Expected: `"study": "ai26"`, `"ai26_tiktok_pilot": true`,
`"media_capture_backend": "filesystem"`, `media_captures >= 1`, **`media_linked >= 1`**, and
`collection_id: ai26_tiktok_multimodal_test`.

Two rules that were learned the hard way on 2026-12-08:

- **Open the single-video page, not the profile feed.** The bytes are attributed through the page
  the media request came from; a feed page plays many videos under one document URL and is
  deliberately left `pending_link` instead of guessed.
- **`media_linked: 0` with `media_captures: 1` means the bytes are safe but unattributed** — check
  the backend log and the record, do not re-run blindly. `media_rejected > 0` means the archive
  refused them (Allas quota, or a partial/range response).

If the launcher insists on Allas, the explicit localhost hatch is:

```sh
LACLAUGPT_AI26_TIKTOK_PILOT_LOCAL_MEDIA=true LACLAUGPT_OBJECT_BACKEND=filesystem
```

Both are required, and the archive lands under the pilot data root as
`media/captured/<sha256>.mp4`.

Check the canonical side:

```sh
set -a; . data/config/fi27-noopunk.env; set +a
PYTHONPATH=. .venv/bin/python - <<'PY'
import os
from pymongo import MongoClient
db = MongoClient(os.environ["LACLAUGPT_MONGODB_URI"])[
    os.environ.get("LACLAUGPT_MONGODB_DATABASE", "spectacleScraper")]
print(list(db["ai26__media"].aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}])))
for row in db["ai26__records"].find(
        {"collection_id": "ai26_tiktok_multimodal_test", "source.platform": "tiktok"}).limit(3):
    refs = [m for m in (row.get("content") or {}).get("media_references", [])
            if m.get("kind") == "video"]
    print(row["source_url"], "| object_ref:", bool(refs and refs[0].get("object_ref")))
PY
```

Expected: at least one `verified` media state and at least one record with
`object_ref: True`. If not, stop and inspect the backend log; do not proceed on captions.

Stop the pilot and restore the normal service:

```sh
# Ctrl-C the launcher, then:
bash scripts/start_ai26_x_capture.sh stop || true
systemctl --user start ai26-capture.service
systemctl --user is-active ai26-capture.service
```

Expected: `active`.

## 3. Build the private approval manifest

The pilot archived the bytes on local disk (Allas writes are still quota-blocked, #396), so the
selector needs `--local-media-root` and `ffprobe` on `PATH`:

```sh
cd ~/repos/LaclauGPT-Data-Analysis
set -a; . ~/repos/LaclauGPT-Data-Collection/data/config/fi27-noopunk.env; set +a
set -a; . ~/.hermes/.env; set +a
export PATH="$HOME/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin:$PATH"
export LACLAUGPT_ALLAS_BUCKET=LaclauGPT-AI26
export LACLAUGPT_ALLAS_REMOTE=s3allas
export LACLAUGPT_ALLAS_LOCAL_ROOT=./Allas
LOCAL_ROOT="$HOME/repos/LaclauGPT-Data-Collection/data/ai26-tiktok-local"

PYTHONPATH=. .venv/bin/python tools/prepare_tiktok_manifest.py \
  --collection-id ai26_tiktok_multimodal_test --limit 2 --dry-run
```

Expected: `selected: 1` (or 2) plus the exact source URLs. It refuses with
`no AI26 TikTok record with a video media reference` when no approved object exists — that
is the fail-closed path, not a bug.

Then materialize (writes `data/ai26_tiktok_smoke_manifest.json`,
`.report.json` and per-record `metadata.json` bundles, all mode 600):

```sh
PYTHONPATH=. .venv/bin/python tools/prepare_tiktok_manifest.py \
  --collection-id ai26_tiktok_multimodal_test --limit 1 \
  --local-media-root "$LOCAL_ROOT"
```

Expected: `selected: 1`, manifest and report paths, one source URL; the report shows
`duration_seconds: 310.28` and `bytes: 16781305` for the `@minjakoskela` speech. Inspect the
report only in private; do not paste it.

## 4. Dry-run the Stage 1 selector

```sh
PYTHONPATH=. .venv/bin/python multimodality/run_pipeline.py \
  --project ai26 --collection ai26__records \
  --approved-videos data/ai26_tiktok_smoke_manifest.json \
  --limit 1 --dry-run
```

Expected: `record=... selected project=ai26` then
`selected=1 completed=0 failed=0` and exit 0. Nothing is sent to the model.

## 5. One video, one step at a time

Set shell variables from the private files:

```sh
URL=$(jq -r 'keys[0]' data/ai26_tiktok_smoke_manifest.json)
VIDEO=$(jq -r --arg u "$URL" '.[$u]' data/ai26_tiktok_smoke_manifest.json)
META=$(jq -r --arg u "$URL" '.records[] | select(.source_url==$u) | .metadata_path' \
  data/ai26_tiktok_smoke_manifest.report.json)
TEXT=$(jq -r '.text' "$META")
RUN="data/ai26_tiktok_smoke/run1"
mkdir -p "$RUN"
printf 'URL=%s\nVIDEO=%s\nMETA=%s\n' "$URL" "$VIDEO" "$META"
```

### Step 1 — preprocessing / transcript

```sh
export PATH="$HOME/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin:$PATH"
PYTHONPATH=. .venv/bin/python multimodality/step_1_preprocess.py \
  --input "$VIDEO" --metadata "$META" --text "$TEXT" \
  --output "$RUN/step_1.md" --log-level DEBUG
```

`ffmpeg`/`ffprobe` must be on `PATH`: Step 1 converts the media to 16 kHz mono WAV and sends it
in spans of `LACLAUGPT_QWENCLOUD_ASR_MAX_AUDIO_BYTES` (default 4 MB ≈ 125 s). Verified on the
5-minute speech: three spans, 44 s wall time, `[1.46s -> 125.00s]`, `[125.08s -> 250.00s]`,
`[250.04s -> 308.09s]`. A single 9.9 MB WAV is refused with HTTP 400 — that is why the spans
exist, not a regression.

Inspect `$RUN/step_1.md`. It must contain the transcript or an explicit
`_transcription error:` marker. If transcription failed, stop here; Step 2 can still run
on video but the run would be incomplete.

### Step 2 — whole-video analysis

```sh
PYTHONPATH=. .venv/bin/python multimodality/step_2_video_analysis.py \
  --video "$VIDEO" --transcript "$RUN/step_1.md" --metadata "$META" --text "$TEXT" \
  --output "$RUN/step_2.md" --no-save --log-level DEBUG
```

**Blocked as of 2026-12-08, measured, not guessed:**

```text
Step 2 failed: Qwen Cloud chat HTTP 400: {"error":{"code":"invalid_parameter_error",
"message":"Download multimodal file timed out","type":"invalid_request_error"}}
```

The video is sent as a base64 `video_url` data URI and a 16,781,305 B / 5-minute MP4 exceeds what
the endpoint will ingest (`fps: 2` sampling is not the limit; the upload is). Two options, both a
methodological decision rather than a code detail:

1. a bounded **analysis rendition** (downscale/transcode a copy, keep the archived original as the
   recorded object, and state the rendition parameters in the report), or
2. **segmented video analysis** with merged output, mirroring the Step 1 span approach, which
   changes how "whole-video" is defined for the method.

Do not silently re-encode: whatever is chosen must be written into the runbook and the methods
note, because it changes what the model was shown. Until then, Steps 3–5 cannot be completed on
this sample (Step 3 needs Step 2's keyframe timestamps).

### Step 3 — frame analysis

Choose at least two timestamps from Step 2's keyframe section and extract exactly those
frames:

```sh
FFMPEG=$HOME/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin/ffmpeg
"$FFMPEG" -nostdin -v error -ss 3.000 -i "$VIDEO" -frames:v 1 -y "$RUN/frame_01.jpg"
"$FFMPEG" -nostdin -v error -ss 12.000 -i "$VIDEO" -frames:v 1 -y "$RUN/frame_02.jpg"

PYTHONPATH=. .venv/bin/python multimodality/step_3_frame_analysis.py \
  --image "$RUN/frame_01.jpg" --timestamp "3.000s (requested seek)" \
  --image "$RUN/frame_02.jpg" --timestamp "12.000s (requested seek)" \
  --metadata "$META" --output "$RUN/step_3.md" --no-save --log-level DEBUG
```

Inspect each frame and the analysis; the timestamp is the requested seek, not a verified
frame time.

### Step 4 — social semiotic synthesis

```sh
PYTHONPATH=. .venv/bin/python multimodality/step_4_social_semiotics.py \
  --text "$TEXT" --metadata "$META" --transcript "$RUN/step_1.md" \
  --video-analysis "$RUN/step_2.md" --frame-analysis "$RUN/step_3.md" \
  --output "$RUN/step_4.md" --no-save --log-level DEBUG
```

Inspect for evidence-linkage, uncertainty and any unsupported inference. AI26 is not the
FI27 election context; the Step 2 system prompt is FI27-specific and needs methodological
review before interpreting AI26 results.

### Step 5 — structured envelope

```sh
PYTHONPATH=. .venv/bin/python multimodality/step_5_postprocess.py \
  --analysis "$RUN/step_4.md" --output "$RUN/step_5.json" --no-save --log-level DEBUG
jq -e '.analysis | type == "string" and length > 0' "$RUN/step_5.json"
```

Expected: exit 0 and a non-empty `analysis` string. The JSON is a transport envelope, not
a new interpretation.

## 6. Optional bounded runner after the manual pass

Only after the five manual steps succeed on one video:

```sh
PYTHONPATH=. .venv/bin/python multimodality/run_pipeline.py \
  --project ai26 --collection ai26__records \
  --approved-videos data/ai26_tiktok_smoke_manifest.json \
  --limit 2 --allow-cloud --resume
```

It writes to `multimodality_ai26_test_results`, keeps logs under
`data/multimodality/tests/ai26/`, and fails closed. No cron or deployment.

## 7. Cleanup and restore

- Confirm `ai26-capture.service` is active and serving `:8765` in text-only mode.
- Leave the test manifest, report and bundles under ignored `data/`; do not commit them.
- Remove `/tmp/ai26_synthetic_red.mp4` if desired; it is synthetic.
- Do not delete `ai26__media` rows or production records without a separate decision.

## 8. Known blockers before a live run

1. **Allas writes are quota-blocked** (#396). The capture and the smoke test run on the explicit
   local-media hatch; production media stays blocked until the quota returns.
2. **Step 2 exceeds the multimodal upload limit** for a 5-minute 16.7 MB video
   (`invalid_parameter_error: Download multimodal file timed out`). Needs the rendition-vs-segment
   decision above; Steps 3–5 depend on it.
3. **Step 2's system prompt is FI27-specific.** AI26 output needs Tomi's methodological review;
   this runbook does not change the prompt.
4. **The Firefox session is manual**, and the video must be opened as its own page (a feed page is
   intentionally left unlinked). The add-on is a temporary install; `ai26-browser.service`
   reinstalls the canonical XPI at `/home/tomi-toivio/snap/firefox/common/a26x/laclaugpt-collector.xpi`,
   which must be rebuilt from `browser/firefox/` after an add-on change.
5. ASR is now span-based; a transcript with ASR errors (names, party names) is normal output, not
   a failure. A failed transcript is reported as `_transcription error:`, never silently treated as
   success.

## Acceptance mapping (#178)

- [x] Collector/sample **verified live**: 16,781,305 B archived, `sha256 736a48d7…`, ffprobe
  h264 576×748 + aac 310.28 s, record `object_ref` set, `ai26__media` row `verified`.
- [x] Video-only selector tested against real AI26 data (one record selected, probed) and still
  fail-closed for empty selections, image-only refs and wrong-study records.
- [x] Gwen Cloud configuration and debugging ready; text and ASR verified live, no secret in argv,
  logs or Git.
- [x] Exact manual commands and expected outputs documented; Tomi can stop after every step.
- [x] No changes to production state beyond the isolated `ai26_tiktok_multimodal_test` rows;
  `ai26-capture.service` stopped for the pilot and restored to text-only mode.
- [ ] Stage 1 completed on the sample — **blocked at Step 2** (payload limit above).
