# Check the Windows -> WSL Ollama endpoint for the LaclauGPT Localhost profile.
#
# Ollama runs in WSL; Windows uses that instance. Do not install a second Windows
# Ollama binary. This script only probes the endpoint and prints the WSL command
# to start it if needed. It never reads or prints credentials.

$ErrorActionPreference = "Stop"

$endpoint = "http://127.0.0.1:11434"
try {
    $tags = Invoke-RestMethod "$endpoint/api/tags" -TimeoutSec 5
    Write-Host "Ollama is reachable at $endpoint"
    $tags.models | Select-Object name, size | Format-Table
    exit 0
} catch {
    Write-Host "Ollama is not reachable at $endpoint."
    Write-Host "Start it in WSL with the repository model directory:"
    Write-Host '  cd "/mnt/c/Users/totoivio/OneDrive - University of Helsinki/LaclauGPT-Data-Analysis"'
    Write-Host '  mkdir -p data/models/ollama'
    Write-Host '  OLLAMA_MODELS="$PWD/data/models/ollama" OLLAMA_HOST=0.0.0.0:11434 ollama serve'
    exit 1
}
