# Localhost on Windows: manual debugging profile (#642)

This is the **Localhost** runtime profile for a normal Windows desktop. It is text-only, uses
Ollama Cloud for inference, and is meant for running one record or a small batch while editing and
debugging the shared pipeline. It is not a second production worker.

The default production profile remains **Laskin**. Nothing here changes Laskin's configuration,
models, schedule or running services.

## Models

| Role | Exact model | Notes |
| --- | --- | --- |
| Step 0 relevance | `clef:27b-cloud` | Ollama Cloud; cheap early screening |
| Most analysis steps | `gemma4:31b-cloud` | Ollama Cloud |
| Explicit lightweight local task | `gemma4:e4b` | the only local model permitted here; never a silent fallback |

The code-level profile is `laclaugpt_data_analysis.deployment.localhost_cloud()`. It selects
`clef:27b-cloud` for `resolve_step0_model()` and `gemma4:31b-cloud` for
`resolve_profile_model()`. Both cloud models require `cloud_allowed=True` and
`llm="ollama-cloud"`; a local-only profile cannot select either by accident.

The machine template is [`config/machines/localhost.yaml`](../config/machines/localhost.yaml). It
declares `frames: false` and `video: false`. Unsupported video work must be rejected or left pending
for CSC Roihu, never marked complete.

## Use the WSL Ollama instance

Ollama runs **inside WSL**, not as a separate Windows installation. The Windows-side repository
uses the WSL Ollama endpoint. Do not install a second Ollama binary under Windows.

Verify from PowerShell that the WSL endpoint is reachable:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags | Select-Object -ExpandProperty models
```

If that fails, start Ollama in WSL with the repository model directory and bind it on all WSL
interfaces so Windows can reach it:

```bash
cd "/mnt/c/Users/totoivio/OneDrive - University of Helsinki/LaclauGPT-Data-Analysis"
mkdir -p data/models/ollama
OLLAMA_MODELS="$PWD/data/models/ollama" OLLAMA_HOST=0.0.0.0:11434 ollama serve
```

The model directory is the repository's untracked `data/models/ollama` directory. Cloud model
metadata is small; local model weights belong there only if you explicitly choose
`gemma4:e4b`. If Ollama is already running with another model directory, do not kill an active
inference job just to move it; cloud models are already available through the running WSL server.

Ollama Cloud needs an explicit sign-in inside WSL. Run this once in an interactive WSL terminal:

```bash
ollama signin
```

Then pull the exact models:

```bash
ollama pull clef:27b-cloud
ollama pull gemma4:31b-cloud
# Optional; only if you have space and explicitly want the local lightweight model:
ollama pull gemma4:e4b
```

Cloud model pulls are metadata-small; inference runs remotely. No model call happens during
`git pull`, import or tests.

The repository helper [`scripts/windows/check_ollama.ps1`](../scripts/windows/check_ollama.ps1)
checks the Windows-to-WSL endpoint and prints the exact WSL start command if it is not reachable.

## Select the Localhost profile

Use environment variables in the PowerShell session. The profile is opt-in; no persistent change is
made to the repository's default Laskin profile.

```powershell
$env:LACLAUGPT_MACHINE = "localhost"
$env:LACLAUGPT_EXECUTION = "cli"
$env:LACLAUGPT_STORAGE = "local"
$env:LACLAUGPT_LLM_MODE = "ollama-cloud"
$env:LACLAUGPT_LLM_MODEL = "gemma4:31b-cloud"
$env:LACLAUGPT_STEP0_MODEL = "clef:27b-cloud"
$env:LACLAUGPT_CLOUD_ALLOWED = "1"
$env:LACLAUGPT_LLM_ENDPOINT = "http://127.0.0.1:11434"
$env:LACLAUGPT_DATA_DIR = ".\data"
```

Verify the effective profile before working:

```powershell
python -c "from laclaugpt_data_analysis.config import load_settings; p=load_settings().deployment_profile; print(p.provenance_metadata()); print('errors:', p.validate())"
```

The printed profile must say `machine=localhost`, `llm=ollama-cloud`, `model=gemma4:31b-cloud` and
`step0_model=clef:27b-cloud`. The data directory must remain under the repository's `data\` root.

## Python environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,ollama,analysis]"
pytest tests/test_deployment_hermes.py
```

## Limits of this increment

The active runtime is still sequenced by
[`stages/runner.py`](../src/laclaugpt_data_analysis/stages/runner.py); the plain `step_1.py` /
`step_6.py` launchers requested by #642 are not added here because the step identifiers and
record-selection contract must be settled first. The profile and exact model routing are ready for
that wiring. Do not treat a text-only local run as evidence that frame or video steps ran.

## Security and logging

- Never put MongoDB, Redis, Allas or Ollama credentials in this page, a tracked YAML file or a log.
- The model directory `data\models\ollama` is untracked runtime data.
- Cloud inference is explicit. There is no silent local-to-cloud fallback.
- Errors must remain visible: do not swallow a failed model, missing credential or unsupported
  modality. A missing verdict is not a `no`.
