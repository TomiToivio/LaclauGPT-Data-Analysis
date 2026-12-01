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

## Install Ollama on Windows

The Windows Ollama binary is installed under `%LOCALAPPDATA%\Programs\Ollama`; model metadata is
kept in this repository's untracked `data\models\ollama` directory so the model identity is easy to
inspect while debugging.

```powershell
$repo = "C:\Users\totoivio\OneDrive - University of Helsinki\LaclauGPT-Data-Analysis"
New-Item -ItemType Directory -Force "$repo\data\models\ollama" | Out-Null

# Persist the model directory for the user, then restart Ollama from the tray
# (or run the serve command below in a separate PowerShell window).
[Environment]::SetEnvironmentVariable(
  "OLLAMA_MODELS",
  "$repo\data\models\ollama",
  "User"
)
$env:OLLAMA_MODELS = "$repo\data\models\ollama"
```

Ollama Cloud needs an explicit sign-in. Run this once in an interactive terminal:

```powershell
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" signin
```

Then pull the exact models:

```powershell
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull clef:27b-cloud
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull gemma4:31b-cloud
# Optional; only if you have space and explicitly want the local lightweight model:
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull gemma4:e4b
```

Cloud model pulls are metadata-small; inference runs remotely. They still require Ollama Cloud
authentication, and no model call happens during `git pull`, import or tests.

If Ollama is not running, start a foreground server from the repository root:

```powershell
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" serve
```

The repository helper [`scripts/windows/start_ollama.ps1`](../scripts/windows/start_ollama.ps1)
does the same with the repository model directory already set.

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
