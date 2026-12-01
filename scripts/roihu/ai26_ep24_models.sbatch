#!/usr/bin/env bash
#SBATCH --job-name=ai26-roihu-test
#SBATCH --partition=gpumedium
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=72
#SBATCH --gres=gpu:gh200:1
#SBATCH --time=36:00:00
set -euo pipefail
umask 077
ROOT=${LACLAUGPT_REPO_ROOT:-${SLURM_SUBMIT_DIR:-$PWD}}
cd "$ROOT"
ENV_FILE=${LACLAUGPT_ENV_FILE:-$ROOT/data/config/ai26/roihu.env}
[[ -f "$ENV_FILE" && $(stat -c %a "$ENV_FILE") =~ ^(400|600)$ ]] || {
    echo "Missing private Roihu env or invalid permissions (400/600)" >&2; exit 2;
}
set -a
source "$ENV_FILE"
set +a
: "${LACLAUGPT_PRIVATE_CONFIG_DIR:?}" "${LACLAUGPT_RUN_ID:?}" "${LACLAUGPT_MONGODB_URI:?}" "${LACLAUGPT_REDIS_URL:?}"
[[ "${LACLAUGPT_PROJECT_ID:-ai26}" == ai26 && "$LACLAUGPT_RUN_ID" == roihu-test-* ]] || {
    echo "Only isolated AI26 roihu-test-* runs allowed" >&2; exit 2;
}
TASKS=${LACLAUGPT_MAX_TASKS:-5}
[[ "$TASKS" =~ ^[1-9][0-9]*$ && "$TASKS" -le 25 ]] || { echo "Task bound must be 1–25"; exit 2; }
for file in analysis.json codebook.json; do
    [[ -r "$LACLAUGPT_PRIVATE_CONFIG_DIR/$file" ]] || { echo "Missing private $file"; exit 2; }
done
export LACLAUGPT_PROFILE=roihu-ep24-models LACLAUGPT_PROJECT_ID=ai26 LACLAUGPT_MACHINE=roihu
export LACLAUGPT_EXECUTION=slurm LACLAUGPT_STORAGE=distributed LACLAUGPT_DATA_BACKEND=mongodb LACLAUGPT_CACHE_BACKEND=redis
export LACLAUGPT_LLM_MODE=local-ollama LLM_MODE=local LLM_ALLOW_CLOUD_FALLBACK=0 LACLAUGPT_CLOUD_ALLOWED=false
export LACLAUGPT_LLM_MODEL=qwen3.8:27b LACLAUGPT_OLLAMA_MODEL=qwen3.8:27b OLLAMA_KEEP_ALIVE=0
# Freeze only in a dedicated directory; never overwrite a production manifest.
export LACLAUGPT_AI26_SHARED_LEASE=0
if [[ "$LACLAUGPT_RUN_ID" == roihu-test-tiktok-pilot-* ]]; then
    export LACLAUGPT_RUNTIME_PROFILE=roihu
    export LACLAUGPT_HANDOFF_PLATFORM=tiktok
    export LACLAUGPT_ROIHU_SEED_READY=1
    export LACLAUGPT_AI26_SHARED_LEASE=1
fi
SEED=()
if [[ "${LACLAUGPT_ROIHU_SEED_READY:-0}" == 1 ]]; then
    : "${LACLAUGPT_HANDOFF_PLATFORM:?explicit test source platform required for seeding}"
    SEED=(--seed-ready)
fi
echo "Profile=$LACLAUGPT_PROFILE run=$LACLAUGPT_RUN_ID tasks=$TASKS"
echo "Frame=qwen3-vl:8b Video=Qwen/Qwen3-VL-8B-Instruct Summary/DNA=qwen3:8b Discourse=qwen3.8:27b"
if [[ "${LACLAUGPT_DRY_RUN:-0}" == 1 ]]; then
    echo "Dry run: no queue, database or model touched"
    exit 0
fi
: "${SLURM_JOB_ID:?submit this file with sbatch}"
module --force purge
module load python-pytorch
module load gcc/13.4.0
module load ffmpeg/7.1-cuda12.4
unset PYTHONPATH PYTHONHOME
VENV=${LACLAUGPT_ROIHU_VENV:-$ROOT/data/venv-roihu}
PY="$VENV/bin/python"
[[ -x "$PY" ]] || { echo "Install the Analysis Roihu venv first"; exit 2; }
export LACLAUGPT_OBJECT_BACKEND=local LACLAUGPT_OBJECT_STORE_REQUIRED=0
MEDIA=$("$PY" - "$LACLAUGPT_PRIVATE_CONFIG_DIR/analysis.json" <<'PY'
import json, sys
from pathlib import Path
print(int(json.loads(Path(sys.argv[1]).read_text()).get("media_analysis_enabled") is True))
PY
)
if [[ "$LACLAUGPT_RUN_ID" == roihu-test-tiktok-pilot-* && "$MEDIA" != 1 ]]; then
    echo "Pilot requires media analysis enabled" >&2; exit 2
fi
if [[ "$MEDIA" == 1 ]]; then
    module load allas
    export LACLAUGPT_S3_ENDPOINT="${LACLAUGPT_S3_ENDPOINT:-https://a3s.fi}"
    : "${LACLAUGPT_HANDOFF_PLATFORM:?explicit video test platform required}"
    : "${LACLAUGPT_S3_BUCKET:?set the AI26 Allas bucket}"
    : "${LACLAUGPT_ROIHU_VLLM_VENV:?point to EP24 Step 3 venv}"
    [[ -x "$LACLAUGPT_ROIHU_VLLM_VENV/bin/python" ]] || exit 2
    export LACLAUGPT_OBJECT_BACKEND=s3 LACLAUGPT_OBJECT_STORE_REQUIRED=1 LACLAUGPT_ROIHU_VIDEO_LAUNCHER="$ROOT/scripts/roihu/native_video.sh"
    # CSC Allas credentials are inherited from allas-conf; no secrets are printed.
fi
: "${LACLAUGPT_ROIHU_OLLAMA_BIN:?point to installed ARM64 Ollama}" "${OLLAMA_MODELS:?point to existing EP24 model store}"
[[ -x "$LACLAUGPT_ROIHU_OLLAMA_BIN" ]] || exit 2
export OLLAMA_HOST="http://127.0.0.1:$((20000 + SLURM_JOB_ID % 20000))"
export LACLAUGPT_LLM_ENDPOINT="$OLLAMA_HOST"
mkdir -p data/logs data/tmp
export TMPDIR="$ROOT/data/tmp"
"$LACLAUGPT_ROIHU_OLLAMA_BIN" serve >"data/logs/roihu-ollama-$SLURM_JOB_ID.log" 2>&1 &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null || true' EXIT
trap 'exit 143' TERM INT
for _ in {1..60}; do
    if "$LACLAUGPT_ROIHU_OLLAMA_BIN" list >/dev/null 2>&1; then break; fi
    kill -0 "$SERVER" || exit 3
    sleep 2
done
MODELS=(qwen3.8:27b qwen3:8b)
[[ "$MEDIA" == 0 ]] || MODELS+=(qwen3-vl:8b)
for model in "${MODELS[@]}"; do
    "$LACLAUGPT_ROIHU_OLLAMA_BIN" show "$model" >/dev/null || { echo "Required model not present: $model"; exit 3; }
done
# First run freezes the existing private codebook/config, never overwriting a manifest.
# A changed source tree/config requires a fresh run directory and explicit run ID.
"$PY" - <<'PYTHON'
import os
from pathlib import Path
from laclaugpt_data_analysis.distributed_worker import FrozenRunManifest
from laclaugpt_data_analysis.freeze_run import write_run_manifest

root = Path(os.environ["LACLAUGPT_PRIVATE_CONFIG_DIR"])
run_id = os.environ["LACLAUGPT_RUN_ID"]
manifest = root / "run-manifest.json"
if not manifest.exists():
    write_run_manifest(private_root=root, analysis_config=root / "analysis.json",
                       codebook=root / "codebook.json", project_id="ai26",
                       run_id=run_id, model="qwen3.8:27b")
if FrozenRunManifest.load(manifest).run_id != run_id:
    raise SystemExit("Private manifest belongs to a different run ID")
PYTHON
# Validate frozen hashes and code before creating any queue or claiming work.
"$PY" -m laclaugpt_data_analysis.distributed_worker \
    --run-manifest "$LACLAUGPT_PRIVATE_CONFIG_DIR/run-manifest.json" \
    --private-config "$LACLAUGPT_PRIVATE_CONFIG_DIR/analysis.json" \
    --codebook "$LACLAUGPT_PRIVATE_CONFIG_DIR/codebook.json" \
    --worker-id "roihu-$SLURM_JOB_ID" --max-tasks "$TASKS" "${SEED[@]}" \
    --reclaim-idle-ms "${LACLAUGPT_RECLAIM_IDLE_MS:-300000}"
