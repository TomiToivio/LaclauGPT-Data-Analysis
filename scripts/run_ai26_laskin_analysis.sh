#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE=${LACLAUGPT_ENV_FILE:-"$ROOT_DIR/data/config/ai26/laskin.env"}
LOCK_FILE=${LACLAUGPT_AI26_ANALYSIS_LOCK:-"$ROOT_DIR/data/tmp/ai26-laskin-analysis.lock"}

mkdir -p "$ROOT_DIR/data/tmp" "$ROOT_DIR/data/logs"
[[ -f "$ENV_FILE" ]] || { echo "missing env file: $ENV_FILE" >&2; exit 2; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

PRIVATE_DIR=${LACLAUGPT_PRIVATE_CONFIG_DIR:-"$ROOT_DIR/data/config/ai26"}

: "${LACLAUGPT_RUN_ID:?required}"
: "${LACLAUGPT_MONGODB_URI:?required}"
: "${LACLAUGPT_REDIS_URL:?required}"
: "${LACLAUGPT_LLM_ENDPOINT:?required}"

# The project-prefixed endpoint is authoritative for this deployment. Export the
# same value as OLLAMA_HOST so native Ollama clients and the analysis provider
# cannot silently talk to different servers.
export OLLAMA_HOST="$LACLAUGPT_LLM_ENDPOINT"

export LACLAUGPT_PROJECT_ID=ai26
# Enable only after coordinated stop/drain of legacy consumers.
if [[ "${LACLAUGPT_AI26_LIVE_SCHEDULING:-0}" == 1 ]]; then
  export LACLAUGPT_AI26_LIVE_ROUTE=${LACLAUGPT_AI26_LIVE_ROUTE:-text}
  export LACLAUGPT_AI26_SHARED_LEASE=1
fi
export LACLAUGPT_MACHINE=linux-server
export LACLAUGPT_EXECUTION=cron
export LACLAUGPT_STORAGE=distributed
export LACLAUGPT_DATA_BACKEND=mongodb
export LACLAUGPT_CACHE_BACKEND=redis
# AI26 Phase 1 currently processes text from MongoDB; media/Allas is inactive.
export LACLAUGPT_OBJECT_BACKEND=local
export LACLAUGPT_OBJECT_STORE_REQUIRED=0
export LLM_MODE=${LLM_MODE:-local}
export LACLAUGPT_LLM_MODE=${LACLAUGPT_LLM_MODE:-local-ollama}
export LLM_ALLOW_CLOUD_FALLBACK=${LLM_ALLOW_CLOUD_FALLBACK:-0}
export LACLAUGPT_LLM_MODEL=${LACLAUGPT_LLM_MODEL:-gemma4:12b}
export LACLAUGPT_OLLAMA_MODEL=${LACLAUGPT_OLLAMA_MODEL:-$LACLAUGPT_LLM_MODEL}
export LACLAUGPT_PRIVATE_CONFIG_DIR="$PRIVATE_DIR"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  printf "[%s] AI26 Laskin analysis skipped: lock held; status=already_running exit_code=3\n" "$(date -Is)" >&2
  exit 3
fi

cd "$ROOT_DIR"
echo "[$(date -Is)] AI26 Laskin analysis start run=$LACLAUGPT_RUN_ID endpoint=$LACLAUGPT_LLM_ENDPOINT"
timeout --signal=TERM --kill-after=30s 9000s laclaugpt-analysis-worker \
  --run-manifest "$PRIVATE_DIR/run-manifest.json" \
  --private-config "$PRIVATE_DIR/analysis.json" \
  --codebook "$PRIVATE_DIR/codebook.json" \
  --worker-id "laskin-cron-${HOSTNAME:-unknown}" \
  --seed-ready \
  --reclaim-idle-ms "${LACLAUGPT_RECLAIM_IDLE_MS:-300000}" \
  --max-tasks "${LACLAUGPT_MAX_TASKS:-10}"
echo "[$(date -Is)] AI26 Laskin analysis end run=$LACLAUGPT_RUN_ID"
