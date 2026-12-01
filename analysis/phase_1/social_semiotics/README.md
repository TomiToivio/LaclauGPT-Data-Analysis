# Phase 1 — social semiotics (#675)

The first of three independently runnable packages. It turns one source item into a description a researcher
can read: what the item represents, who appears in it, what it says, and how it makes meaning — including
political and ideological content, described but not yet interpreted through discourse theory.

Phase 2 (Laclauian discourse analysis) reads this package's output. Phase 3 (DNA/SNA/RDF) is optional and not
implemented.

## The five steps

| Step | File | Does | Skips when |
|---|---|---|---|
| 1 | `step_1_preprocess.py` | joins title and body, asks for a transcript and a keyframe | there is no text or media |
| 2 | `step_2_multimodal_analysis.py` | describes one keyframe or image | there is no image or keyframe |
| 3 | `step_3_video_analysis.py` | describes a video | there is no video file |
| 4 | `step_4_social_semiotics.py` | writes the human-readable analysis | there is no text |
| 5 | `step_5_postprocess.py` | splits the analysis into a lead and sections, refuses a thin one | there is no analysis |

Every skip is recorded with its reason. "No image to look at" and "we forgot to look" must never look the
same in the data.

## Running it

```python
from social_semiotics import Phase1Store, SourceItem, run_phase_1


def analyze(
    prompt: str, media: str
) -> str: ...  # your model: a local Ollama endpoint, a cluster job, or a fake in a test


store = Phase1Store("phase1.sqlite3")
result = run_phase_1(
    SourceItem(source_id="https://example.org/a/1", project_id="ai26", text="…", language="fi"),
    store,
    analyze=analyze,
)
print(result.analysis)
```

Add this directory to `sys.path` (or install it as a package) before importing `social_semiotics`.

## Resumability

Each step's result is stored in SQLite under `(project_id, source_id, step)`. A second call skips every step
already `done`, so a run that failed at the analysis step retries the analysis and nothing else. A failed
step stops the run — the next step would analyse an empty input — and **stays** in the store so the retry
knows exactly where to start.

## What is deliberately absent

No codebooks, context injection, entity canonicalisation, RAG, knowledge graphs or orchestration framework.
The issue asks for the basics first, and every one of those would add a way for the description to depend on
something other than the source.

No provider is imported: `analyze(prompt, media) -> str` is injected, so the same code runs against a local
model on Laskin, a video model on Roihu, or a fake in a test.

## Command-line running

From the repository root, save a SourceItem JSON (e.g. `{"source_id":"1","project_id":"ai26","text":"Example source"}`) under `data/phase1/`. Set `PHASE1_BASE_URL` (including `/v1` where required) and optionally `PHASE1_API_KEY`.

```bash
python -m analysis.phase_1.social_semiotics data/phase1/source.json --model YOUR_MODEL
```

For video set `video_path`, `PHASE1_VIDEO_BASE_URL`, optionally `PHASE1_VIDEO_API_KEY`, and `--video-model`. The CLI uses ffmpeg/ffprobe and optional local Whisper (`--whisper-model`) for media extraction. Text-only inputs do not need those dependencies. Only use explicitly authorized endpoints. Use a fresh checkpoint database when inputs, prompts or models change.

## What is not implemented yet

- Phase 2, and any handoff format between the phases beyond this package's stored results.
- Migration of legacy results into this store. The old pipeline is untouched.

## Approved methodological basis

See [METHODOLOGY.md](METHODOLOGY.md) for the three mandatory sources, chapter-level rationale and proposed system prompts for steps 2–4. The proposals are not yet active; review and validate before replacing the current prompts.

See [SOURCES.md](SOURCES.md) for the same three sources pinned to page numbers in the copies on disk, the concept-by-step mapping, and the one documented deviation: we do not use the populism book as a populism classifier, because the theory of populist reason is applied to all political material.
