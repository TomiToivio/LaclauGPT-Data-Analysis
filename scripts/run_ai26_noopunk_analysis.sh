#!/usr/bin/env bash
# AI26 Phase 2 analysis on NooPunk -- a BOUNDED batch (issue LaclauGPT#71),
# scheduled every 10 minutes by the NooPunk user timer
# (noopunk-ai26-analysis.timer; owner direction 2027-01-02). There is no cron
# entry and no perpetual scheduler here: each tick runs one bounded batch and
# exits -- see docs/AI26_NOOPUNK_ANALYSIS.md. Laskin's cron is the other node.
#
# The owner uses NooPunk as a desktop: AI26 analysis here runs on Qwen Cloud only
# and never on local Ollama (Tomi, 2027-01-02; provider contract 2026-12-08).
#
# PROVIDER CONTRACT (Tomi, 2026-12-08): AI26 analysis on NooPunk runs on **Qwen Cloud**
# (the OpenAI-compatible DashScope endpoint), and that is required -- not a default a
# later change may trade for a local model.
#
# `--model qwen` therefore runs `analysis/run.py`, which speaks
# `POST <base>/chat/completions`. The `--model local|cloud` modes still drive the
# distributed worker (Ollama's /api/chat protocol) and are LEGACY PLUMBING TESTS: a
# green Ollama run is not evidence that NooPunk analysis works.
#
# Usage:
#   run_ai26_noopunk_analysis.sh --model qwen [--items F] [--workdir D] [--max-tasks N] [--dry-run]
#   run_ai26_noopunk_analysis.sh --model local|cloud [--max-tasks N] [--dry-run]
#
#   --model qwen    Qwen Cloud        (REQUIRED for real AI26 analysis on NooPunk)
#   --model local   gemma4:e2b        (legacy Ollama plumbing test only)
#   --model cloud   gemma4:31b-cloud  (legacy Ollama plumbing test only)
#
#   --max-tasks N   bounded batch size (default 3, deliberately small). For --model
#                   qwen it is the number of records turned into items.
#   --items F       items JSON for analysis/run.py. Omit it and the wrapper maps up
#                   to --max-tasks real ai26__records into $workdir/items.json
#                   (read-only on the corpus).
#   --workdir D     where analysis/run.py writes its SQLite stores and artefacts
#                   (default data/analysis/noopunk-<UTC timestamp>). This path does
#                   NOT write to MongoDB; the AI26 corpus is read-only here.
#   --dry-run       validate configuration and exit without claiming work
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE=${LACLAUGPT_ENV_FILE:-"$ROOT_DIR/data/config/ai26/noopunk.env"}
LOCK_FILE=${LACLAUGPT_AI26_ANALYSIS_LOCK:-"$ROOT_DIR/data/tmp/ai26-noopunk-analysis.lock"}

MODEL_KIND="local"
MAX_TASKS="${LACLAUGPT_MAX_TASKS:-3}"
DRY_RUN=0
ITEMS_FILE=""
WORKDIR=""

while (( $# )); do
  case "$1" in
    --model)      MODEL_KIND="${2:-}"; shift 2 ;;
    --max-tasks)  MAX_TASKS="${2:-}"; shift 2 ;;
    --items)      ITEMS_FILE="${2:-}"; shift 2 ;;
    --workdir)    WORKDIR="${2:-}"; shift 2 ;;
    --dry-run)    DRY_RUN=1; shift ;;
    -h|--help)    sed -n '2,32p' "${BASH_SOURCE[0]}"; exit 0 ;;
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
# The Qwen Cloud credential is a MATCHED PAIR: a base URL and the API key that
# belongs to the same workspace. Two pairs exist on a typical host
# (LACLAUGPT_QWENCLOUD_* and DASHSCOPE_*), and they are not interchangeable —
# an ap-southeast-1 base URL paired with a stale DASHSCOPE_API_KEY answers
# "HTTP 401 Unauthorized" on every item, while the same request with the live
# key succeeds. So take both halves from one family, preferring
# LACLAUGPT_QWENCLOUD_*, and say out loud when the halves do not match.
QWEN_PAIR=""
case "$MODEL_KIND" in
  qwen)
    # Qwen Cloud: the required provider for AI26 analysis on NooPunk.
    MODEL="${LACLAUGPT_QWENCLOUD_MODEL:-${LACLAUGPT_LLM_CLOUD_MODEL:-qwen3.8-flash}}"
    # Resolve each half independently, preferring the Qwen Cloud family, then
    # decide whether the two halves came from the same family.
    if [[ -n "${LACLAUGPT_QWENCLOUD_BASE_URL:-}" ]]; then
      QWEN_BASE="$LACLAUGPT_QWENCLOUD_BASE_URL"
      QWEN_BASE_VAR="LACLAUGPT_QWENCLOUD_BASE_URL"
    elif [[ -n "${DASHSCOPE_BASE_URL:-}" ]]; then
      QWEN_BASE="$DASHSCOPE_BASE_URL"
      QWEN_BASE_VAR="DASHSCOPE_BASE_URL"
    else
      QWEN_BASE=""
      QWEN_BASE_VAR=""
    fi
    if [[ -n "${LACLAUGPT_QWENCLOUD_API_KEY:-}" ]]; then
      QWEN_KEY="$LACLAUGPT_QWENCLOUD_API_KEY"
      QWEN_KEY_VAR="LACLAUGPT_QWENCLOUD_API_KEY"
    elif [[ -n "${DASHSCOPE_API_KEY:-}" ]]; then
      QWEN_KEY="$DASHSCOPE_API_KEY"
      QWEN_KEY_VAR="DASHSCOPE_API_KEY"
    else
      QWEN_KEY=""
      QWEN_KEY_VAR=""
    fi
    [[ -n "$QWEN_BASE" ]] || fail "Qwen Cloud base URL missing: set LACLAUGPT_QWENCLOUD_BASE_URL (or DASHSCOPE_BASE_URL)"
    [[ -n "$QWEN_KEY" ]] || fail "Qwen Cloud API key missing: set LACLAUGPT_QWENCLOUD_API_KEY (or DASHSCOPE_API_KEY)"
    QWEN_PAIR="$QWEN_BASE_VAR + $QWEN_KEY_VAR"
    if [[ "${QWEN_BASE_VAR%%_BASE_URL}" != "${QWEN_KEY_VAR%%_API_KEY}" ]]; then
      echo "WARNING: the Qwen Cloud base URL comes from $QWEN_BASE_VAR and the key from $QWEN_KEY_VAR. A key from one family against the other family's endpoint is the measured cause of 'HTTP 401 Unauthorized' on this host; export the complete LACLAUGPT_QWENCLOUD_* pair if the run 401s." >&2
    fi
    # analysis/run.py's adapter (analysis/phase_1/social_semiotics/inference.py)
    # reads the LACLAUGPT_*_BASE_URL / LACLAUGPT_*_API_KEY / LACLAUGPT_*_MODEL
    # names, with the VIDEO_* names taking precedence. Export the identical pair
    # under every name it consults so no half of it can go missing.
    export LACLAUGPT_LLM_BASE_URL="$QWEN_BASE"
    export LACLAUGPT_VIDEO_BASE_URL="$QWEN_BASE"
    export LACLAUGPT_LLM_API_KEY="$QWEN_KEY"
    export LACLAUGPT_VIDEO_API_KEY="$QWEN_KEY"
    export LACLAUGPT_LLM_MODEL="$MODEL"
    export LACLAUGPT_VIDEO_MODEL="$MODEL"
    # The spelling the previous refusal message told operators to use.
    export LLM_BASE_URL="$QWEN_BASE"
    export LLM_MODEL="$MODEL"
    echo "provider: Qwen Cloud pair=$QWEN_PAIR model=$MODEL" >&2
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

# The endpoint that will actually be called: for qwen it is the resolved pair's
# base URL, which need not equal LACLAUGPT_LLM_ENDPOINT (that variable is the
# worker's Ollama-protocol endpoint and is a different service).
if [[ "$MODEL_KIND" == qwen ]]; then
  EFFECTIVE_ENDPOINT="$QWEN_BASE"
else
  EFFECTIVE_ENDPOINT="$LACLAUGPT_LLM_ENDPOINT"
fi
echo "[$(date -Is)] AI26 NooPunk analysis: model=$MODEL mode=$MODEL_KIND batch=$MAX_TASKS endpoint=$EFFECTIVE_ENDPOINT"

if (( DRY_RUN )); then
  if [[ "$MODEL_KIND" == qwen ]]; then
    echo "provider-pair: $QWEN_PAIR"
    echo "credential: $QWEN_KEY_VAR present (value not shown)"
    echo "harness: analysis/run.py"
  fi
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

# --- Qwen Cloud: the documented analysis entry point -------------------------
# `analysis/run.py` is the OpenAI-compatible phase-1/2/3 harness; the distributed
# worker speaks Ollama's /api/chat protocol and is therefore the wrong client for
# a /compatible-mode/v1 endpoint (it answers HTTP 404 there, and a sibling canary
# that reached it reported a TimeoutError with nothing persisted).
#
# The batch is bounded twice over: `--max-tasks` caps how many records are turned
# into items, and `timeout` caps the wall clock. Both are deliberate — this is an
# interactive workstation, not an analysis node (docs/AI26_NOOPUNK_ANALYSIS.md).
if [[ "$MODEL_KIND" == qwen ]]; then
  PYTHON_BIN="${LACLAUGPT_PYTHON:-$ROOT_DIR/.venv/bin/python}"
  [[ -x "$PYTHON_BIN" ]] || fail "python not found at $PYTHON_BIN; set LACLAUGPT_PYTHON"

  if [[ -z "$WORKDIR" ]]; then
    WORKDIR="$ROOT_DIR/data/analysis/noopunk-$(date -u +%Y%m%dT%H%M%SZ)"
  fi
  mkdir -p "$WORKDIR"

  if [[ -z "$ITEMS_FILE" ]]; then
    # No hand-written items: map real ai26__records (read-only) into the item
    # schema, so the run names the corpus documents it analysed instead of a
    # pasted-in text block.
    ITEMS_FILE="$WORKDIR/items.json"
    echo "[$(date -Is)] building a bounded items file from ai26__records (limit $MAX_TASKS)"
    "$PYTHON_BIN" -m laclaugpt_data_analysis.ai26_items --limit "$MAX_TASKS" --out "$ITEMS_FILE" \
      || fail "could not build an items file from the corpus; pass --items explicitly"
  fi
  [[ -s "$ITEMS_FILE" ]] || fail "items file is missing or empty: $ITEMS_FILE"

  # A test seam, not a feature: it lets the repository test the environment the
  # adapter receives without spending a paid call on the hosted endpoint.
  RUN_PY="${LACLAUGPT_NOOPUNK_RUN_PY:-$ROOT_DIR/analysis/run.py}"
  [[ -f "$RUN_PY" ]] || fail "analysis harness not found: $RUN_PY"

  # Phase 3 is the optional DNA/SNA/controversy/RDF group. The operational AI26 run stops at
  # phase 2 (#745): `analysis/run.py` keeps the researcher's switchboard default, and this
  # invocation overrides it, so the run log states which phases actually ran.
  ANALYSIS_PHASES=${LACLAUGPT_ANALYSIS_PHASES:-phase_1,phase_2}

  echo "[$(date -Is)] AI26 Qwen Cloud analysis: model=$MODEL pair=$QWEN_PAIR items=$ITEMS_FILE workdir=$WORKDIR phases=$ANALYSIS_PHASES"
  set +e
  timeout --signal=TERM --kill-after=30s 7200s \
    "$PYTHON_BIN" "$RUN_PY" --items "$ITEMS_FILE" --workdir "$WORKDIR" --phases "$ANALYSIS_PHASES"
  status=$?
  set -e
  # `analysis/run.py` writes SQLite stores and phase-3 artefacts under --workdir.
  # It does not write to MongoDB: the AI26 corpus is read-only here.
  echo "[$(date -Is)] AI26 Qwen Cloud analysis end run=$LACLAUGPT_RUN_ID status=$status workdir=$WORKDIR"
  exit "$status"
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
