# AI26/FI27 local TikTok smoke test

This is a bounded **researcher test**, not a production worker. It uses existing
five-step scripts unchanged, the configured MongoDB, and an isolated result
collection `multimodality_<project>_test_results` in the same database.
No source processing flags or visualization handoff are modified.

Install the existing multimodality requirements, ffprobe and ffmpeg. Configure
the existing MongoDB and Qwen Cloud environment variables privately. Prepare
a JSON file under ignored `data/` mapping each exact Mongo source URL to an
already available and explicitly cloud-approved local video file. Do not use
EP24 material or acquire new AI26 video bytes contrary to Collection policy.

Example (synthetic placeholders; use the actual authorized input collection):

```sh
python multimodality/run_pipeline.py --project fi27 --collection YOUR_COLLECTION \
  --approved-videos data/approved-fi27.json --limit 3 --dry-run
python multimodality/run_pipeline.py --project fi27 --collection YOUR_COLLECTION \
  --approved-videos data/approved-fi27.json --limit 3 --allow-cloud --resume
```

Repeat independently for AI26 with eligible approved videos and its collection.
The manifest is researcher approval, not automatic detection of access rights.
Video streams are checked with ffprobe, keyframe timestamps are bounded to the
media duration, and all step outputs must exist. Extracted frames use requested
seek timestamps, not independently verified actual frame timestamps.
The runner fails rather than guessing if the model emits no recognizable
keyframe heading. Review the four documents and JSON before interpreting any
results. Step 5 currently validates JSON object shape only; semantic fidelity
still requires human review. The Step 2 system prompt is FI27-specific; AI26
results therefore require explicit methodological review. It is not modified here.

The runner prints stage progress and keeps per-record private console/debug
logs, artifacts and local SQLite/CSV backups below `data/multimodality/tests/`.
Do not publish those logs. MongoDB write failures are failures, not successful
fallbacks. A repeat with `--resume` skips completed test records; without it a
test can be repeated. No concurrent production claims are implemented here.

## Selection before approval (umbrella #178)

`select_video_sample.py` answers "which TikTok records have a video whose bytes are actually
on this host?" without processing anything. It reads the canonical collection, keeps only
records whose `content.media_references` carry a video `local_ref`/`object_ref` that exists
and ffprobes as a real video stream, and refuses to emit an empty sample.

```sh
python multimodality/select_video_sample.py --project ai26 --limit 3
python multimodality/select_video_sample.py --project ai26 --limit 3 \
  --output data/approved-ai26.json
```

Exit status 2 means nothing was eligible; 3 means an explicitly requested `--source-url` is
not eligible. The exclusion census is part of the output: `media_not_archived` (a declared
video whose signed URL expired and whose bytes were never stored) is a different research fact
from `no_video_attachment`. The manifest is the `--approved-videos` file the runner below
consumes, so selection stays a separate, visible approval step.

## Production gate

Before scheduling anything, validate both studies locally, including correct
project routing and output fidelity. Existing cloud-specific standalone steps
do not by themselves establish non-video routing on Laskin or vLLM compatibility
on Roihu. Use reviewed provider adapters without changing the scientific prompts.
Then implement atomic claim/lease ownership, bounded retries, a non-overlapping
Laskin cron for non-video work, and a Roihu Slurm/FirecREST smoke job for video
work. Test authenticated Mongo/Redis reachability from actual compute nodes
through approved restricted network paths. Do not enable jobs or open public
database ports based on this smoke-test runner. NooPunk remains the collector
and administration host.
