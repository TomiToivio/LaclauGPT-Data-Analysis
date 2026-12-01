# AI26 on CSC Roihu using the EP24 model profile (#642)

This is an isolated, bounded test batch, not a second production worker. Laskin's
existing text-only configuration and scheduler are unchanged. The batch invokes
the same canonical Analysis worker and Redis/Mongo run-scoped result contracts.
Do not use the historical EP24 dataset, database credentials or private codebook
as AI26 input. The EP24 model cache and runtime venv can be reused.

## Model and module mapping

Reference: [EP24 ep24_models.py](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/9d4f0b4/ep24_models.py),
[Roihu modules/resources](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/9d4f0b4/scripts/roihu/roihu_step_profiles.sh)
and [vLLM video implementation](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/blob/9d4f0b4/experiments/vllm_video_test.py).
These are the public source defaults, not a claim that the private deployed cache
or overrides have been inspected.

| EP24 step | Shared AI26 stage | Roihu model/backend |
| --- | --- | --- |
| 0 | relevance (if explicitly enabled) | existing AI26 typed gate; no EP24 equivalent |
| 1 | preprocess | shared deterministic preprocessing; EP24 ASR/OCR inputs are not fabricated |
| 2 | frame | qwen3-vl:8b / Ollama |
| 3 | video | Qwen/Qwen3-VL-8B-Instruct / native vLLM |
| 4 | summary | qwen3:8b / Ollama |
| 5 | postprocess | deterministic AI26 stage (EP24 uses qwen3:4b) |
| 6 | discourse | qwen3.8:27b / Ollama, pinned |
| 7 | DNA | qwen3:8b / Ollama, when existing DNA config enables it |
| 8 | SNA | current shared graph projection; EP24 extraction uses qwen3:8b |
| 9 | RDF | deterministic existing exporter; not automatically run by the record worker |

GH200, 72 CPUs, gpumedium, 36h match EP24's GPU job shape. Video uses the
separate python-vllm module, GCC 14.3 and FFmpeg; other stages use python-pytorch,
GCC 13.4 and FFmpeg 7.1 CUDA 12.4. The vLLM bridge attaches the original native
video with EP24's 0.85 GPU memory fraction, 32768 context and sampling settings.
It does not apply EP24's corpus-specific one-second trim. Native decoder coverage
is recorded separately from sampled-image coverage; no exact timestamps or audio
evidence are fabricated. Ollama keep-alive is zero to release GPU memory between
calls. The bridge starts vLLM per video request; measure throughput before scaling.

## Configure once

From the repository root, prepare the Analysis ARM64 venv on a suitable Roihu
allocation (see existing `scripts/roihu/install_ai26.sh`).
Use a **new private directory per test run** containing copies of the AI26
`analysis.json` and effective `codebook.json`, with mode 600. Do not copy the
production manifest. Do not modify the Laskin files. For text-only tests leave
`media_analysis_enabled` false. For video tests enable it and both
`frame_analysis_enabled` and `video_analysis_enabled` in the test config.
Allas credentials must be provisioned by `allas-conf`; the bucket and object
prefix must be AI26-scoped. No EP24 storage is read.

Create or edit `data/config/ai26/roihu.env` (mode 600) using
`deployment/ai26.roihu.ep24-models.env.example` as a template. Reuse shared
Mongo/Redis settings from the private AI26 configuration. Do not publish or paste
credentials. Set model-store and venv paths to your actual Roihu EP24 installation.
The new batch creates a manifest on first execution if absent and refuses a
mismatched run ID. Resubmit with the same run ID/config/commit to resume; use
a new private run directory and ID for changed source/configuration.

## Submit

```bash
git pull --ff-only
export LACLAUGPT_ENV_FILE="$PWD/data/config/ai26/roihu.env"
LACLAUGPT_DRY_RUN=1 bash scripts/roihu/ai26_ep24_models.sbatch
mkdir -p data/logs
sbatch --account="$CSC_PROJECT" --output=data/logs/roihu-%j.out \
  scripts/roihu/ai26_ep24_models.sbatch
squeue -u "$USER"
```

Set `CSC_PROJECT` to your allocated project if not already set. By default
the worker consumes only pre-seeded tasks in the isolated test run. To seed a
bounded selection directly from AI26 handoff set `LACLAUGPT_ROIHU_SEED_READY=1`
and `LACLAUGPT_HANDOFF_PLATFORM` to the exact approved test platform in the
private env. Limit 1–25 tasks per invocation; default 5. Do not point the worker
at production's run. For a future video test use a dedicated AI26 test source
selection and inspect all handoff object references before enabling it.

Check `data/logs/roihu-<jobid>.out`, `sacct -j <jobid>` and the run's Mongo
results. Re-submit the same command after an interruption. Do not infer stage
completeness merely because the Slurm job exits successfully.

## Remaining verification

No actual Roihu allocation was available when implementing this profile. Model
tags, ARM64 module availability, GPU memory, Allas, vLLM native processing and
Mongo/Redis connectivity must be confirmed on-cluster. ASR/OCR specialist wiring,
full standalone Localhost profile, production video routing across machines and
complete SNA/RDF orchestration remain follow-ups under #642. No deployment or
production queue migration is performed here.
