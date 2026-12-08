#!/usr/bin/env bash
# AI26 Phase 2 analysis on NooPunk -- a BOUNDED, USER-ACTIVATED batch
# (issue LaclauGPT#71).
#
# NooPunk is an interactive workstation: analysis is OFF BY DEFAULT and runs only
# when the user asks for it. There is deliberately NO cron entry and no perpetual
# scheduler here -- see docs/AI26_NOOPUNK_ANALYSIS.md. Laskin remains the
# always-on execution node; this wrapper exists so the user can test the full
# pipeline against the same shared queue without permanently consuming the GPU.
#
# PROVIDER CONTRACT (Tomi, 2026-12-08): AI26 analysis on NooPunk runs on **Qwen Cloud**
# (the OpenAI-compatible DashScope endpoint), and that is required -- not a default a
# later change may trade for a local model. This wrapper drives the distributed worker
# through OllamaProvider, so its --model modes below are LEGACY PLUMBING TESTS and do not
# satisfy the provider contract. The path that produces AI26 analysis output on NooPunk
# is `analysis/run.py` with the Qwen Cloud environment; see docs/AI26_NOOPUNK_ANALYSIS.md.
#
# Usage:
#   run_ai26_noopunk_analysis.sh [--model local|cloud] [--max-tasks N] [--dry-run]
#
#   --model qwen    Qwen Cloud        (REQUIRED for real AI26 analysis on NooPunk)
#   --model local   gemma4:e2b        (legacy Ollama plumbing test only)
#   --model cloud   gemma4:31b-cloud  (legacy Ollama plumbing test only)
#
# The Ollama modes above are legacy plumbing. They do NOT satisfy the provider
# contract: AI26 analysis on NooPunk runs on Qwen Cloud (owner directive
# 2026-12-08, docs/AI26_NOOPUNK_ANALYSIS.md). A green Ollama run here is not
# evidence that NooPunk analysis works.
#   --max-tasks N   bounded batch size (default 3, deliberately small)
#   --dry-run       validate configuration and exit without claiming work
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE=${LACLAUGPT_ENV_FILE:-"$ROOT_DIR/data/config/ai26/noopunk.env"}
LOCK_FILE=${LACLAUGPT_AI26_ANALYSIS_LOCK:-"$ROOT_DIR/data/tmp/ai26-noopunk-analysis.lock"}

MODEL_KIND="local"
MAX_TASKS="${LACLAUGPT_MAX_TASKS:-3}"
DRY_RUN=0

while (( $# )); do
  case "$1" in
    --model)      MODEL_KIND="${2:-}"; shift 2 ;;
    --max-tasks)  MAX_TASKS="${2:-}"; shift 2 ;;
    --dry-run)    DRY_RUN=1; shift ;;
    -h|--help)    sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "ERROR: unknown argument '$1'" >&2; exit 2 ;;
  esac
done

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

case "$MODEL_KIND" in
  qwen) ;;
  local|cloud)
    fail "--model $MODEL_KIND is legacy Ollama plumbing and does not satisfy the provider contract; use --model qwen (Qwen Cloud) for AI26 analysis on NooPunk" ;;
  *) fail "--model must be qwen (required), or local/cloud for legacy plumbing (got '$MODEL_KIND')" ;;
esac
case "$MAX_TASKS" in
  ''|*[!0-9]*) fail "--max-tasks must be a positive integer (got '$MAX_TASKS')" ;;
esac
(( MAX_TASKS >= 1 )) || fail "--max-tasks must be at least 1"

mkdir -p "$ROOT_DIR/data/tmp" "$ROOT_DIR/data/logs"
[[ -f "$ENV_FILE" ]] || fail "missing env file: $ENV_FILE (NooPunk settings live in the private repository)"

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

PRIVATE_DIR=${LACLAUGPT_PRIVATE_CONFIG_DIR:-"$ROOT_DIR/data/config/ai26"}

# Same required surface as Laskin: the shared distributed AI26 backend. NooPunk
# must not substitute a local store, so these are required rather than optional.
: "${LACLAUGPT_RUN_ID:?required}"
: "${LACLAUGPT_MONGODB_URI:?required}"
: "${LACLAUGPT_REDIS_URL:?required}"
: "${LACLAUGPT_S3_BUCKET:?required}"
: "${LACLAUGPT_LLM_ENDPOINT:?required}"

export OLLAMA_HOST="$LACLAUGPT_LLM_ENDPOINT"

# --- identity: identical to Laskin except for the machine class ---
export LACLAUGPT_PROJECT_ID=ai26
# Enable only after coordinated stop/drain of legacy consumers.
if [[ "${LACLAUGPT_AI26_LIVE_SCHEDULING:-0}" == 1 ]]; then
  export LACLAUGPT_AI26_LIVE_ROUTE=${LACLAUGPT_AI26_LIVE_ROUTE:-video-first}
  export LACLAUGPT_AI26_SHARED_LEASE=1
fi
export LACLAUGPT_MACHINE=laptop          # interactive workstation, not linux-server
export LACLAUGPT_EXECUTION=interactive   # user-activated, not cron
export LACLAUGPT_STORAGE=distributed
export LACLAUGPT_DATA_BACKEND=mongodb
export LACLAUGPT_CACHE_BACKEND=redis
export LACLAUGPT_OBJECT_BACKEND=s3

# --- model selection: explicit, logged, and never a silent cloud upgrade ---
case "$MODEL_KIND" in
  qwen)
    # Qwen Cloud: the required provider for AI26 analysis on NooPunk.
    MODEL="${LACLAUGPT_QWENCLOUD_MODEL:-${LACLAUGPT_LLM_CLOUD_MODEL:-qwen3.8-flash}}"
    QWEN_BASE="${LACLAUGPT_QWENCLOUD_BASE_URL:-${DASHSCOPE_BASE_URL:-}}"
    QWEN_KEY="${LACLAUGPT_QWENCLOUD_API_KEY:-${DASHSCOPE_API_KEY:-}}"
    [[ -n "$QWEN_BASE" ]] || fail "Qwen Cloud base URL missing: set LACLAUGPT_QWENCLOUD_BASE_URL (or DASHSCOPE_BASE_URL)"
    [[ -n "$QWEN_KEY" ]] || fail "Qwen Cloud API key missing: set LACLAUGPT_QWENCLOUD_API_KEY (or DASHSCOPE_API_KEY)"
    # analysis/run.py resolves the endpoint from these names (inference.py).
    export LACLAUGPT_LLM_BASE_URL="$QWEN_BASE"
    export LACLAUGPT_LLM_API_KEY="$QWEN_KEY"
    echo "provider: Qwen Cloud ($QWEN_BASE) model $MODEL" >&2
    ;;
  local)
    MODEL="${LACLAUGPT_LLM_MODEL:-gemma4:e2b}"
    ;;
  cloud)
    MODEL="${LACLAUGPT_LLM_CLOUD_MODEL:-gemma4:31b-cloud}"
    echo "NOTE: legacy Ollama cloud model explicitly requested: $MODEL" >&2
    ;;
esac

export LLM_MODE="$MODEL_KIND"
if [[ "$MODEL_KIND" == qwen ]]; then
  export LACLAUGPT_LLM_MODE="external"
else
  export LACLAUGPT_LLM_MODE="$([ "$MODEL_KIND" = cloud ] && echo cloud-ollama || echo local-ollama)"
fi
# Cloud fallback from the local path stays off: a local run that silently
# escalated to the cloud model would be both a rules fork and an unasked cost.
export LLM_ALLOW_CLOUD_FALLBACK=0
export LACLAUGPT_LLM_MODEL="$MODEL"
export LACLAUGPT_OLLAMA_MODEL="$MODEL"
export LACLAUGPT_PRIVATE_CONFIG_DIR="$PRIVATE_DIR"

echo "[$(date -Is)] AI26 NooPunk analysis: model=$MODEL mode=$MODEL_KIND batch=$MAX_TASKS endpoint=$LACLAUGPT_LLM_ENDPOINT"

if (( DRY_RUN )); then
  echo "dry-run: configuration validated; no work claimed"
  exit 0
fi

# A bounded batch, guarded against overlapping interactive runs. NooPunk should
# not race Laskin: claim a small number of tasks and exit.
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "AI26 NooPunk analysis already running; exiting cleanly" >&2
  exit 0
fi

cd "$ROOT_DIR"
if [[ "$MODEL_KIND" == qwen ]]; then
  fail "Qwen Cloud analysis runs through analysis/run.py (OpenAI-compatible), not the Ollama-protocol worker. Build items from AI26 records and run: LLM_BASE_URL=\$LACLAUGPT_LLM_BASE_URL LLM_MODEL=$MODEL analysis/run.py --items <items.json> --workdir <dir>"
fi
timeout --signal=TERM --kill-after=30s 9000s laclaugpt-analysis-worker \
  --run-manifest "$PRIVATE_DIR/run-manifest.json" \
  --private-config "$PRIVATE_DIR/analysis.json" \
  --codebook "$PRIVATE_DIR/codebook.json" \
  --worker-id "noopunk-interactive-${HOSTNAME:-unknown}" \
  --seed-ready \
  --reclaim-idle-ms "${LACLAUGPT_RECLAIM_IDLE_MS:-300000}" \
  --max-tasks "$MAX_TASKS"
echo "[$(date -Is)] AI26 NooPunk analysis end run=$LACLAUGPT_RUN_ID"
