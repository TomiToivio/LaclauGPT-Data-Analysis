# Phase 1 — social semiotics (issue #675)

This isolated development package does not change production. Run from the
repository root after installing the existing package (`pip install -e .`).
Use local or explicitly authorized OpenAI-compatible endpoints. Text-only sources
do not require ffmpeg, Whisper, or a video model.

Create `data/phase1/source.json` with a synthetic record:
```json
{"source_url":"https://example.invalid/1","source_id":"1","projects":["AI26"],"text":"Example source"}
```

Set `PHASE1_BASE_URL` to your text/image endpoint's base URL (including /v1 as
appropriate), and optionally `PHASE1_API_KEY`. Then run:

```bash
python -m analysis.phase_1.social_semiotics data/phase1/source.json --model YOUR_MODEL
```

For video, add a local `video` path to the input JSON and configure
`PHASE1_VIDEO_BASE_URL`, `PHASE1_VIDEO_API_KEY` (if required) and
`--video-model YOUR_VIDEO_MODEL`. The endpoint must accept native video_url
inputs. ffmpeg and ffprobe extract the keyframe and inspect audio. Supply a
transcript or install openai-whisper and use --whisper-model for videos with
audio. An image-only source supplies an image path instead.

The five numbered files contain the scientific steps. Each result is checkpointed
in the isolated SQLite database under data/phase1; repeat the command to resume
failed work. It is a single-worker prototype. Use a fresh database for changed
inputs, model or prompt settings. The versioned phase1-1 envelope preserves source
identity, memberships, metadata, prose, structured data and step-level provenance.
This is a shadow handoff format, not a migration or replacement for CanonicalRecord.
No cloud fallback occurs. Only use approved endpoints and synthetic media for
testing. A real Roihu/Laskin integration and canonical handoff validation remain
required before production. Phases 2 and 3 are deliberately not implemented.
