# Start the Windows Ollama server for the LaclauGPT Localhost profile.
#
#   powershell -ExecutionPolicy Bypass -File scripts\windows\start_ollama.ps1
#
# The model directory is repository-local and untracked. Cloud authentication is
# a one-time `ollama signin` step; this script does not read or print credentials.

$ErrorActionPreference = "Stop"

$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$modelDir = Join-Path $repo "data\models\ollama"
New-Item -ItemType Directory -Force $modelDir | Out-Null

$ollama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
if (-not (Test-Path $ollama)) {
    throw "Ollama not found at $ollama. Install Ollama 0.40.19 or set the portable path explicitly."
}

$env:OLLAMA_MODELS = $modelDir
Write-Host "OLLAMA_MODELS=$env:OLLAMA_MODELS"
Write-Host "Starting Ollama in the foreground; press Ctrl+C to stop."
& $ollama serve
