# AI26 TikTok + Gwen Cloud Stage 1 smoke test (#178)

**Status: prepared 2026-12-07.** No live TikTok capture was executed by the agent. The
manual run below is Tomi's; it stops after every step. Existing AI26 TikTok records carry
CDN URLs only, not approved video objects, so the pilot capture is the first real gate.

## What is already verified

- `@minjakoskela` is a public TikTok profile: **12,900 followers, 228 videos** (public page,
  2026-12-07).
- Gwen Cloud (Qwen Cloud) credentials, text and video endpoint:
  - `qwen3.8-flash` text call returned `OK`;
  - `qwen3.8-flash` video call on a synthetic 2-second red MP4 returned `Red`.
  - Verified 2026-12-07 from this checkout. No private media sent.
- MongoDB currently holds **332 AI26 TikTok records**, but **0** carry an approved
  `object_ref`/`local_ref`; `ai26__media` is empty. They are old caption-plus-CDN-URL rows,
  not test-ready videos.
- The running `ai26-capture.service` is the **text-only** profile
  (`ai26_tiktok_pilot: false`, `media_captures: 0`). The pilot needs the separate launcher
  below.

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
`"media_capture_backend": "s3"`, `media_captures >= 1`.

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

```sh
cd ~/repos/LaclauGPT-Data-Analysis
set -a; . ~/repos/LaclauGPT-Data-Collection/data/config/fi27-noopunk.env; set +a
set -a; . ~/.hermes/.env; set +a
export LACLAUGPT_ALLAS_BUCKET=LaclauGPT-AI26
export LACLAUGPT_ALLAS_REMOTE=s3allas
export LACLAUGPT_ALLAS_LOCAL_ROOT=./Allas

PYTHONPATH=. .venv/bin/python tools/prepare_tiktok_manifest.py \
  --collection-id ai26_tiktok_multimodal_test --limit 2 --dry-run
```

Expected: `selected: 1` (or 2) plus the exact source URLs. It refuses with
`no AI26 TikTok record with a video media reference` when no approved object exists —
that is the fail-closed path, not a bug.

Then materialize (writes `data/ai26_tiktok_smoke_manifest.json`,
`.report.json` and per-record `metadata.json` bundles, all mode 600):

```sh
PYTHONPATH=. .venv/bin/python tools/prepare_tiktok_manifest.py \
  --collection-id ai26_tiktok_multimodal_test --limit 1
```

Expected: `selected: 1`, manifest and report paths, one source URL. Inspect the report
only in private; do not paste it.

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
PYTHONPATH=. .venv/bin/python multimodality/step_1_preprocess.py \
  --input "$VIDEO" --metadata "$META" --text "$TEXT" \
  --output "$RUN/step_1.md" --log-level DEBUG
```

Inspect `$RUN/step_1.md`. It must contain the transcript or an explicit
`_transcription error:` marker. If transcription failed, stop here; Step 2 can still run
on video but the run would be incomplete.

### Step 2 — whole-video analysis

```sh
PYTHONPATH=. .venv/bin/python multimodality/step_2_video_analysis.py \
  --video "$VIDEO" --transcript "$RUN/step_1.md" --metadata "$META" --text "$TEXT" \
  --output "$RUN/step_2.md" --no-save --log-level DEBUG
```

Inspect for a chronological analysis and a bounded final keyframe section. If no
recognizable keyframe heading appears, stop.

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

1. **No verified AI26 TikTok video objects exist yet.** The 332 existing rows have CDN
   URLs only; the pilot capture in step 2 is the first real test.
2. **Allas credentials and bucket** must be present in the private runtime; the launcher
   reads them from `s3allas` in the local rclone config and writes them only to a 0600
   temporary env.
3. **The Firefox session is manual.** The add-on only captures TikTok video responses when
   a real public video is played in the authorized profile.
4. **Step 2's system prompt is FI27-specific.** AI26 output needs Tomi's methodological
   review; this runbook does not change the prompt.
5. Step 1 ASR was not probed with synthetic speech on 2026-12-07 (no local speech
   synthesizer); the text/video chat path was verified. A failed transcript is reported,
   never silently treated as success.

## Acceptance mapping (#178)

- [x] Collector/sample **prepared**; `@minjakoskela` verified public, launcher and private
  study config ready — but live video capture is still Tomi's manual step.
- [x] Video-only selector implemented and fail-closed tested with synthetic records; real
  AI26 data currently fails closed because no approved objects exist.
- [x] Gwen Cloud configuration verified for text and synthetic video without leaked secrets.
- [x] Exact manual commands and expected outputs documented; every step can be stopped.
- [x] No production state, cron, deployment or locked methodology changed.
