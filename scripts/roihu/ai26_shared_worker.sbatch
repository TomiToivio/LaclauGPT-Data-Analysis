#!/usr/bin/env bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:gh200:1
#SBATCH --mem=48G
#SBATCH --time=04:00:00
set -euo pipefail
umask 077
: "${LACLAUGPT_ROIHU_ENV_FILE:?}" "${LACLAUGPT_ROIHU_CHECKOUT:?}" "${SLURM_JOB_ID:?}"
[[ $(stat -c %a "$LACLAUGPT_ROIHU_ENV_FILE") =~ ^(400|600)$ ]] || exit 2
set -a
source "$LACLAUGPT_ROIHU_ENV_FILE"
set +a
cd "$LACLAUGPT_ROIHU_CHECKOUT"
[[ "${LACLAUGPT_PROJECT_ID:-}" == ai26 && "${LACLAUGPT_AI26_SHARED_LEASE:-0}" == 1 ]] || exit 2
export LACLAUGPT_MACHINE=roihu LACLAUGPT_EXECUTION=slurm
export LACLAUGPT_STORAGE=distributed LACLAUGPT_DATA_BACKEND=mongodb LACLAUGPT_CACHE_BACKEND=redis
if [[ "${LACLAUGPT_AI26_LIVE_SCHEDULING:-0}" == 1 ]]; then
  export LACLAUGPT_AI26_LIVE_ROUTE=${LACLAUGPT_AI26_LIVE_ROUTE:-video-first}
fi
if [[ "${LACLAUGPT_AI26_LIVE_ROUTE:-legacy}" == video-first ]]; then
  export LACLAUGPT_OBJECT_BACKEND=s3 LACLAUGPT_OBJECT_STORE_REQUIRED=1
else
  export LACLAUGPT_OBJECT_BACKEND=local LACLAUGPT_OBJECT_STORE_REQUIRED=0
fi
export LACLAUGPT_LLM_MODE=local-ollama LLM_MODE=local LLM_ALLOW_CLOUD_FALLBACK=0
export LACLAUGPT_CLOUD_ALLOWED=false LACLAUGPT_LLM_MODEL=gemma4:12b LACLAUGPT_OLLAMA_MODEL=gemma4:12b
module --force purge
module load "${LACLAUGPT_ROIHU_PYTHON_MODULE:-python-pytorch}"
unset PYTHONPATH PYTHONHOME
PY=data/venv-roihu/bin/python
"$PY" -m laclaugpt_data_analysis.roihu_shared_preflight
# Use a job-local Ollama server, never the Laskin machine or a cloud endpoint.
export OLLAMA_HOST="http://127.0.0.1:$((20000 + SLURM_JOB_ID % 20000))"
export LACLAUGPT_LLM_ENDPOINT="$OLLAMA_HOST"
: "${OLLAMA_MODELS:?configure the pre-provisioned pinned model directory}"
mkdir -p data
"$LACLAUGPT_ROIHU_OLLAMA_BIN" serve > "data/ollama-$SLURM_JOB_ID.log" 2>&1 &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null || true' EXIT
trap 'exit 143' TERM INT
for _ in {1..60}; do
  if "$LACLAUGPT_ROIHU_OLLAMA_BIN" show "$LACLAUGPT_LLM_MODEL" >/dev/null 2>&1; then break; fi
  kill -0 "$SERVER" || exit 3
  sleep 2
done
"$LACLAUGPT_ROIHU_OLLAMA_BIN" show "$LACLAUGPT_LLM_MODEL" >/dev/null
# One canonical record worker executes the registry stages in order. Laskin is
# the single graph publisher initially. Both workers may seed; leases prevent
# simultaneous computation of duplicate deliveries.
# Each cycle has a hard deadline below the three-hour shared lease.
timeout --signal=TERM --kill-after=30s 9000s data/venv-roihu/bin/laclaugpt-analysis-worker \
  --run-manifest "$LACLAUGPT_PRIVATE_CONFIG_DIR/run-manifest.json" \
  --private-config "$LACLAUGPT_PRIVATE_CONFIG_DIR/analysis.json" \
  --codebook "$LACLAUGPT_PRIVATE_CONFIG_DIR/codebook.json" \
  --worker-id "roihu-$SLURM_JOB_ID" --seed-ready --max-tasks "${LACLAUGPT_MAX_TASKS:-25}" \
  --reclaim-idle-ms "${LACLAUGPT_RECLAIM_IDLE_MS:-300000}"
