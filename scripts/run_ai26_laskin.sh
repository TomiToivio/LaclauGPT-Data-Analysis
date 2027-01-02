#!/usr/bin/env bash
# AI26 distributed analysis on Laskin — manual bring-up and cron entry point.
#
# Architecture (docs/AI26_DISTRIBUTED_WORKER.md): the worker is BOUNDED. It
# claims at most --max-tasks tasks and exits. Cron therefore drains the queue
# every few minutes; nothing here starts a perpetual scheduler or an immortal
# worker.
#
# Usage:
#   scripts/run_ai26_laskin.sh --once            one bounded cycle
#   scripts/run_ai26_laskin.sh --debug --once    verbose diagnostics on stdout
#   scripts/run_ai26_laskin.sh --check           preflight only, no work
#   scripts/run_ai26_laskin.sh --force-unlock    clear a lock left by a killed wrapper (#554)
#
# Gate only the executed Analysis checkout; warn about sibling drift.
# LACLAUGPT_CYCLE_MAX_SECONDS (default 9000) bounds the worker; LACLAUGPT_REPORT_MAX_SECONDS
# (default 1800) bounds the periodic report, which runs after it inside the same flock (#360).
#   scripts/run_ai26_laskin.sh                   same as --once (cron-safe)
#
# Exit codes: 0 success, 2 configuration/preflight failure, 3 already running,
#             4 periodic-report failure, 5 analysis lock file cannot be opened (#865),
#             otherwise worker status is propagated.
set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# The private root is machine-specific and must never be committed. Supply it
# through the environment; the wrapper fails fast when it is missing.
PRIVATE_ROOT=${LACLAUGPT_PRIVATE_ROOT:-}
PRIVATE_CONFIG_DIR=${LACLAUGPT_PRIVATE_CONFIG_DIR:-}
LOCK_FILE=${LACLAUGPT_AI26_ANALYSIS_LOCK:-}

MAX_TASKS=${LACLAUGPT_MAX_TASKS:-10}
RECLAIM_IDLE_MS=${LACLAUGPT_RECLAIM_IDLE_MS:-300000}
# Wall-clock ceiling for one bounded cycle (issue #332): --max-tasks bounds how
# much WORK is claimed, never how long it may take, so a single task blocked on
# a socket read held the flock for 6 h+ (measured 382 min on 2026-10-09) while
# every hourly tick exited "already running".
#
# 150 min is evidence-based, not round-numbered. Of 495 logged cycles the median
# is 9 min and p90 is 41, but FOUR succeeded (status=0) above the documented
# 30-70 min band: 110.3, 110.2, 85.7 and 74.3 min. A 70-min ceiling truncates
# all four mid-work, and even 90 min would clip the 110-min pair. The ceiling
# exists to break a pathological hang, not a slow-but-healthy cycle, so it must
# clear the observed healthy maximum (110.3 min) with real margin: 150 min is
# +36%, and still kills the 382-min hang at less than half its observed length.
CYCLE_MAX_SECONDS=${LACLAUGPT_CYCLE_MAX_SECONDS:-9000}
if [[ ! "$CYCLE_MAX_SECONDS" =~ ^[1-9][0-9]*$ ]]; then
  printf 'ERROR: LACLAUGPT_CYCLE_MAX_SECONDS must be a positive integer (seconds)\\n' >&2
  exit 2
fi
CYCLE_KILL_GRACE_SECONDS=${LACLAUGPT_CYCLE_KILL_GRACE_SECONDS:-30}
# The periodic report runs *after* the worker and *inside* the same flock, so an
# unbounded report starves the next tick instead of failing it: 38 logged ticks
# have already exited with "already running; exiting cleanly" (13:05, 14:05 and
# 16:05 on 2026-10-15 alone). Its own observed healthy duration is ~4 min
# (10:33->10:37, 11:53->11:57, 13:09->13:13, 15:46->15:50), so 15 min clears it
# by ~3.5x at the original 15-minute ceiling; the current 30-minute default
# allows additional headroom as the report corpus grows. The worker has had exactly this
# watchdog since #332; the report did not (issue #360).
REPORT_MAX_SECONDS=${LACLAUGPT_REPORT_MAX_SECONDS:-1800}
if [[ ! "$REPORT_MAX_SECONDS" =~ ^[1-9][0-9]*$ ]]; then
  printf 'ERROR: LACLAUGPT_REPORT_MAX_SECONDS must be a positive integer (seconds)\n' >&2
  exit 2
fi
RUN_MODE="once"
CHECK_ONLY=0
DEBUG_FLAG=0
FORCE_UNLOCK=0

# Issue #506: persist an outcome even if preflight rejects before a worker starts.
# This journal is private and never contains env variables, input records or prompts.
TICK_STAGE="preflight"
WORKER_STATUS=""
REPORT_STATUS=""
# #554: `timeout` is not a process-group leader by default, so killing the wrapper left the
# worker alive and holding the inherited flock. The worker is now started with `setsid`
# (its own process group) and this function terminates that whole group on any exit path.
WORKER_GROUP_PID=""
LOCK_PID_FILE=""
kill_worker_group() {
  [[ -n "$WORKER_GROUP_PID" ]] || return 0
  if kill -0 "$WORKER_GROUP_PID" 2>/dev/null; then
    printf '[%s] WARNING: wrapper exiting while the worker group is alive; terminating pgid=%s\n' \
      "$(date -Is)" "$WORKER_GROUP_PID" >&2
    terminate_group "$WORKER_GROUP_PID" 5
  fi
  [[ -z "$LOCK_PID_FILE" ]] || rm -f "$LOCK_PID_FILE"
}
record_tick_on_exit() {
  local code=$?
  trap - EXIT
  kill_worker_group
  # #554: --force-unlock is a recovery command, not a cycle. Recording it as exit 0 would
  # log a `cycle_completed` event and reset the very stall streak the operator is recovering
  # from, turning a real stall into an apparently healthy hour.
  if (( FORCE_UNLOCK )); then
    return 0
  fi
  local telemetry_dir="${PRIVATE_CONFIG_DIR:-${PRIVATE_ROOT:+$PRIVATE_ROOT/analysis/ai26}}"
  if [[ -n "$telemetry_dir" && -d "$telemetry_dir" ]]; then
    local args=(--path "$telemetry_dir/logs/ai26-analysis-ticks.jsonl"
                --stage "$TICK_STAGE" --exit-code "$code"
                --progress-path "$telemetry_dir/logs/ai26-worker-progress.json"
                --worker-status "$WORKER_STATUS" --report-status "$REPORT_STATUS"
                --skip-threshold "${LACLAUGPT_AI26_SKIP_ALERT_THRESHOLD:-3}"
                --reject-threshold "${LACLAUGPT_AI26_REJECT_ALERT_THRESHOLD:-2}"
                --stall-threshold "${LACLAUGPT_AI26_STALL_ALERT_THRESHOLD:-3}")
    # #862 item 3: a worker that actually started stamps the cycle's beginning so the
    # journal can carry elapsed runtime; a skip or preflight failure has no start stamp.
    [[ -z "${CYCLE_STARTED:-}" ]] || args+=(--cycle-started "$CYCLE_STARTED")
    (( CHECK_ONLY )) && args+=(--check-only)
    local sha=""
    sha=$(git -C "$ROOT_DIR" rev-parse --short HEAD 2>/dev/null) || true
    [[ -z "$sha" ]] || args+=(--git-sha "$sha")
    local interpreter="$ROOT_DIR/.venv/bin/python"
    [[ -x "$interpreter" ]] || interpreter=python3
    if ! PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
      "$interpreter" -m laclaugpt_data_analysis.ai26_tick_telemetry "${args[@]}"; then
      printf '[%s] WARNING: AI26 tick journal append failed; verify journal path and permissions\n' "$(date -Is)" >&2
    fi
    # #577: name a provider-capacity outage in the log itself, so an 18-hour park reads as one
    # dated interval instead of eighteen identical failures. Read-only: it never changes the
    # cycle's status, and a report failure must not fail the cycle.
    if [[ -f "$telemetry_dir/logs/ai26-analysis-ticks.jsonl" ]]; then
      local outage=""
      outage=$(PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
        "$interpreter" -m laclaugpt_data_analysis.ai26_capacity_outage \
        --journal "$telemetry_dir/logs/ai26-analysis-ticks.jsonl" 2>/dev/null) || true
      [[ -z "$outage" ]] || printf '[%s] %s\n' "$(date -Is)" "$outage"
    fi
  else
    printf '[%s] WARNING: private telemetry directory unavailable; no tick JSONL written\n' "$(date -Is)" >&2
  fi
}
trap record_tick_on_exit EXIT
# #554: a plain `kill <wrapper>` must not leave the worker group behind. Converting the
# signal into a normal exit runs the EXIT trap, which terminates the group and releases
# the lock. SIGKILL cannot be caught; `9>&-` on the worker keeps even that case recoverable
# by `--force-unlock`.
trap 'exit 143' TERM
trap 'exit 130' INT
trap 'exit 129' HUP

while [[ $# -gt 0 ]]; do
  case "$1" in
    --once)   RUN_MODE="once" ;;
    --debug)  DEBUG_FLAG=1 ;;
    --check)  CHECK_ONLY=1 ;;
    --force-unlock) FORCE_UNLOCK=1 ;;
    -h|--help)
      sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0 ;;
    *)
      echo "unknown option: $1" >&2
      exit 2 ;;
  esac
  shift
done

log() { printf '[%s] %s\n' "$(date -Is)" "$*"; }

fail() { printf '[%s] ERROR: %s\\n' "$(date -Is)" "$*" >&2; exit 2; }

# ---------------------------------------------------------------- preflight --
[[ -d "$ROOT_DIR" ]] || fail "repository root not found: $ROOT_DIR"
[[ -n "$PRIVATE_ROOT" ]] || fail "LACLAUGPT_PRIVATE_ROOT is required (machine-specific private root; never committed)"
[[ -d "$PRIVATE_ROOT" ]] || fail "private root not found: $PRIVATE_ROOT"
if [[ -z "$PRIVATE_CONFIG_DIR" ]]; then
  PRIVATE_CONFIG_DIR="$PRIVATE_ROOT/analysis/ai26"
fi
if [[ -z "$LOCK_FILE" ]]; then
  LOCK_FILE="$PRIVATE_CONFIG_DIR/run/ai26-laskin-analysis.lock"
fi
# #554: a lock path containing a shell glob once produced a literal `*.lock` file, because
# the path was quoted at the redirect and therefore never expanded. Fail loudly instead of
# creating a file nobody expects.
case "$LOCK_FILE" in
  *'*'*|*'?'*|*'['*) fail "lock path contains a shell glob and would be created literally: $LOCK_FILE" ;;
esac
LOCK_PID_FILE="${LOCK_FILE}.pid"

# ------------------------------------------------------------- force-unlock --
# Recovering from a killed wrapper must be one documented command (#554). The flock is
# held by whichever process inherited fd 9 — historically an orphaned `timeout` and its
# worker, left behind when the wrapper itself was killed. This helper refuses while the
# wrapper is alive, refuses to signal a PID that is not an AI26 worker, and only clears
# the lock once no live holder remains.
# >>> lock helpers (#865)
# A skip is only diagnosable if it names the holder. Two facts were missing and both are cheap: the pid file
# (`<lock>.pid`, written as "worker_pid wrapper_pid") and whether those pids answer. Without them a skip could
# not be told apart from a stall, which is exactly what the 103-minute unexplained gap on 2026-12-10 was.
#
# LOCK_PROBE_STATUS is the third state the old boolean threw away: 0 free, 1 held, 2 the lock file could not be
# opened at all. An I/O or permission fault on the lock file must never be reported as contention.
LOCK_PROBE_STATUS=0

lock_is_free() {
  # The 2>/dev/null must apply to this group, not to the shell: `exec 8>>file 2>/dev/null`
  # would permanently point the script's own stderr at /dev/null and silence the refusal
  # message that makes this command usable.
  LOCK_PROBE_STATUS=0
  if ! { exec 8>>"$LOCK_FILE"; } 2>/dev/null; then
    LOCK_PROBE_STATUS=2
    return 1
  fi
  if flock -n 8; then
    flock -u 8
    exec 8>&-
    return 0
  fi
  exec 8>&-
  LOCK_PROBE_STATUS=1
  return 1
}

# Holder facts for a skip line: who the pid file names, and whether each is alive.
lock_holder_fields() {
  local worker_pid="" wrapper_pid="" pid_file="absent" wrapper_state="unknown" worker_state="unknown"
  if [[ -f "$LOCK_PID_FILE" ]]; then
    pid_file="present"
    read -r worker_pid wrapper_pid <"$LOCK_PID_FILE" 2>/dev/null || true
  fi
  if [[ -n "$wrapper_pid" ]]; then
    if kill -0 "$wrapper_pid" 2>/dev/null; then wrapper_state="yes"; else wrapper_state="no"; fi
  fi
  if [[ -n "$worker_pid" ]]; then
    if kill -0 "$worker_pid" 2>/dev/null; then worker_state="yes"; else worker_state="no"; fi
  fi
  printf 'holder_wrapper=%s alive=%s holder_worker=%s alive=%s pid_file=%s' \
    "${wrapper_pid:-none}" "$wrapper_state" "${worker_pid:-none}" "$worker_state" "$pid_file"
}
# <<< lock helpers (#865)

terminate_group() {
  local pid="$1" grace="$2" i
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for ((i = 0; i < grace * 2; i++)); do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 0.5
  done
  kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
  sleep 1
}

force_unlock() {
  [[ -e "$LOCK_FILE" ]] || { log "no lock file at $LOCK_FILE; nothing to unlock"; return 0; }
  local worker_pid="" wrapper_pid="" cmd
  if [[ -f "$LOCK_PID_FILE" ]]; then
    read -r worker_pid wrapper_pid < "$LOCK_PID_FILE" || true
  fi
  if [[ -n "$wrapper_pid" ]] && kill -0 "$wrapper_pid" 2>/dev/null; then
    printf 'refusing to unlock: wrapper pid %s is alive and owns the cycle\n' "$wrapper_pid" >&2
    return 2
  fi
  if [[ -n "$worker_pid" ]] && kill -0 "$worker_pid" 2>/dev/null; then
    cmd=$(tr '\0' ' ' < "/proc/$worker_pid/cmdline" 2>/dev/null || true)
    case "$cmd" in
      *laclaugpt-analysis-worker*) ;;
      *)
        printf 'refusing to unlock: pid %s is not an AI26 worker (%s)\n' "$worker_pid" "${cmd:-unknown}" >&2
        return 2
        ;;
    esac
    log "orphaned worker pid=$worker_pid (wrapper gone); terminating its process group"
    terminate_group "$worker_pid" 10
  fi
  if lock_is_free; then
    rm -f "$LOCK_PID_FILE"
    log "lock cleared: no live holder for $LOCK_FILE"
    return 0
  fi
  if (( LOCK_PROBE_STATUS == 2 )); then
    printf 'refusing to unlock: the lock file cannot be opened at all: %s\n' "$LOCK_FILE" >&2
    return 2
  fi
  printf 'refusing to unlock: the lock is still held; inspect with: fuser -v %s\n' "$LOCK_FILE" >&2
  return 2
}

if (( FORCE_UNLOCK )); then
  force_unlock
  exit $?
fi

ENV_FILE=${LACLAUGPT_ENV_FILE:-"$PRIVATE_CONFIG_DIR/laskin.env"}
[[ -f "$ENV_FILE" ]] || fail "missing private environment file: $ENV_FILE"

# Load the private runtime contract. Cron inherits no interactive shell, which
# is the whole reason this wrapper exists.
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

# GNU timeout is required for the worker watchdog (issue #332).
# `setsid` isolates the worker into its own process group so a wrapper exit can terminate
# it as a unit (#554); without it the group kill below is a no-op and the fix silently
# degrades, so fail loudly instead.
if ! command -v setsid >/dev/null 2>&1; then
  fail "setsid is required to isolate and clean up the AI26 worker process group"
fi
if ! command -v timeout >/dev/null 2>&1; then
  fail "GNU timeout is required for the AI26 worker watchdog"
fi

# Required settings: fail fast rather than half-run a distributed job.
: "${LACLAUGPT_PROJECT_ID:?LACLAUGPT_PROJECT_ID is required}"
: "${LACLAUGPT_RUN_ID:?LACLAUGPT_RUN_ID is required}"
: "${LACLAUGPT_MONGODB_URI:?LACLAUGPT_MONGODB_URI is required}"
: "${LACLAUGPT_REDIS_URL:?LACLAUGPT_REDIS_URL is required}"

[[ "$LACLAUGPT_PROJECT_ID" == "ai26" ]] || fail "this wrapper only runs the ai26 project"

# Analysis semantics come from the project layer; capability from the machine
# layer; scheduling from this cron layer. Never hard-code credentials here.
export LACLAUGPT_MACHINE=${LACLAUGPT_MACHINE:-laskin}
export LACLAUGPT_EXECUTION=${LACLAUGPT_EXECUTION:-cron}
export LACLAUGPT_STORAGE=${LACLAUGPT_STORAGE:-distributed}
export LACLAUGPT_DATA_BACKEND=${LACLAUGPT_DATA_BACKEND:-mongodb}
export LACLAUGPT_CACHE_BACKEND=${LACLAUGPT_CACHE_BACKEND:-redis}
# AI26 is text-only. MongoDB/Redis remain required; no media/object storage.
# Enable only after coordinated stop/drain of legacy consumers.
if [[ "${LACLAUGPT_AI26_LIVE_SCHEDULING:-0}" == 1 ]]; then
  export LACLAUGPT_AI26_LIVE_ROUTE=${LACLAUGPT_AI26_LIVE_ROUTE:-text}
  export LACLAUGPT_AI26_SHARED_LEASE=1
fi
# Shared-run opt-in must outlive the maximum watchdog duration, including kill grace.
if [[ "${LACLAUGPT_AI26_SHARED_LEASE:-0}" == 1 ]]; then
  [[ "$CYCLE_KILL_GRACE_SECONDS" =~ ^[0-9]+$ ]] || fail "invalid kill grace"
  (( CYCLE_MAX_SECONDS + CYCLE_KILL_GRACE_SECONDS < 10800 )) || fail "cycle exceeds shared lease"
fi
export LACLAUGPT_OBJECT_BACKEND=local
export LACLAUGPT_OBJECT_STORE_REQUIRED=0
export LACLAUGPT_LLM_MODE=${LACLAUGPT_LLM_MODE:-local-ollama}
export LACLAUGPT_LLM_MODEL=${LACLAUGPT_LLM_MODEL:-gemma4:12b}
export LACLAUGPT_LLM_ENDPOINT=${LACLAUGPT_LLM_ENDPOINT:-http://127.0.0.1:11500}
export LACLAUGPT_CALLER=${LACLAUGPT_CALLER:-laskin-cron}
# Issue #899: scope the handoff to the production collection so a sibling test
# collection under the same project id (ai26_tiktok_multimodal_test) is never
# claimed by the production worker. Defaults to the ai26 collection for this host.
export LACLAUGPT_COLLECTION_ID=${LACLAUGPT_COLLECTION_ID:-ai26}
log "collection scope: ${LACLAUGPT_COLLECTION_ID}"
# Qwen Cloud override — load credentials from qwencloud.env if present.
if [[ "${LACLAUGPT_LLM_ALLOW_QWENCLOUD:-0}" == "1" ]]; then
  export LACLAUGPT_LLM_MODE="qwen-cloud"
  export LACLAUGPT_QWENCLOUD_MODEL="${LACLAUGPT_QWENCLOUD_MODEL:-qwen3.8-flash}"
  QWC_ENV="/home/tomi/.config/laclaugpt/ai26/qwencloud.env"
  if [[ -r "$QWC_ENV" ]]; then
    set -a; . "$QWC_ENV"; set +a
    log "Qwen Cloud: loaded $QWC_ENV"
  else
    log "WARNING: qwencloud.env not found at $QWC_ENV — ensure LACLAUGPT_QWENCLOUD_API_KEY is set"
  fi
  # The Qwen label must name the Qwen model, never the local Ollama pin.
  export LACLAUGPT_LLM_MODEL="${LACLAUGPT_QWENCLOUD_MODEL:-qwen3.8-flash}"
  # Qwen Cloud is the most verbose model on this leg: at the default 4096-token first
  # structured budget about a third of the calls stop at finish_reason=length and the
  # ladder retries the same call at 8192 (34 first-call truncations in the 2027-01-02
  # log, median 41.5 s of a wasted call each in the 2027-01-02 provider comparison).
  # Start the ladder at 8192 for this leg only; the ceiling stays 16384 and an explicit
  # LACLAUGPT_STRUCTURED_NUM_PREDICT still wins (exported before this branch or in
  # qwencloud.env).
  export LACLAUGPT_STRUCTURED_NUM_PREDICT="${LACLAUGPT_STRUCTURED_NUM_PREDICT:-8192}"
fi
# Cloud inference is never silently enabled for a research run (unless Qwen Cloud override).
if [[ "${LACLAUGPT_LLM_ALLOW_QWENCLOUD:-0}" == "1" ]]; then
  export LACLAUGPT_CLOUD_ALLOWED=true
  export LLM_ALLOW_CLOUD_FALLBACK=0
else
  export LACLAUGPT_CLOUD_ALLOWED=false
  export LLM_ALLOW_CLOUD_FALLBACK=0
fi

# Debug/trace are opt-in. Trace additionally allows full prompt/evidence
# bodies into the log, so it must be requested explicitly.
if (( DEBUG_FLAG )); then
  export LACLAUGPT_DEBUG=${LACLAUGPT_DEBUG:-1}
fi

# Resolve the interpreter without relying on an interactive shell or PATH.
PY="$ROOT_DIR/.venv/bin/python"
[[ -x "$PY" ]] || fail "virtualenv interpreter not found: $PY (create it and pip install -e '.[remote,ollama]')"

# Ollama preflight: the endpoint must answer and the model must be present.
# Skipped for Qwen Cloud mode (line 350 override).
if [[ "${LACLAUGPT_LLM_ALLOW_QWENCLOUD:-0}" != "1" ]]; then
  OLLAMA_BASE="${LACLAUGPT_LLM_ENDPOINT%/}"
  if command -v curl >/dev/null 2>&1; then
    if ! curl -fsS --max-time 10 "$OLLAMA_BASE/api/tags" -o /tmp/ai26-ollama-tags.$$ 2>/dev/null; then
      fail "Ollama endpoint unreachable: $OLLAMA_BASE (start Ollama or fix LACLAUGPT_LLM_ENDPOINT)"
    fi
    if ! grep -q "\"${LACLAUGPT_LLM_MODEL}\"" /tmp/ai26-ollama-tags.$$; then
      rm -f /tmp/ai26-ollama-tags.$$
      fail "model '${LACLAUGPT_LLM_MODEL}' not present on $OLLAMA_BASE (ollama pull ${LACLAUGPT_LLM_MODEL})"
    fi
    rm -f /tmp/ai26-ollama-tags.$$
    log "ollama ok: $OLLAMA_BASE serves ${LACLAUGPT_LLM_MODEL}"
  else
    log "curl not available; skipping Ollama preflight"
  fi
fi

# Configuration validation (offline, redacted).
if ! "$PY" -m laclaugpt_data_analysis.preflight; then
  fail "preflight reported a configuration problem; refusing to claim tasks"
fi

# #240/#784: a cycle that legitimately outlasts the hourly period still holds the flock when
# the next tick starts. deploy_update then declines to fast-forward (correct, the lock is the
# only thing it cannot override) and the strict drift gate below turns that ordinary overrun
# into a fatal-looking "failed deployment verification" ERROR - a report that the deployment is
# broken when the truth is that a cycle is running. Probe the lock first, after the read-only
# preflight and before any deployment gate, and record the skip exactly as a concurrent run
# already does. --check stays honest: it never claims work, so it still verifies deployment.
if (( ! CHECK_ONLY )); then
  if ! lock_is_free; then
    if (( LOCK_PROBE_STATUS == 2 )); then
      log "AI26 Laskin analysis skipped: lock_unavailable; status=lock_error exit_code=5 site=prelock reason=cannot_open_lock_file path=$LOCK_FILE"
      exit 5
    fi
    log "AI26 Laskin analysis skipped: lock held; status=already_running exit_code=3 site=prelock $(lock_holder_fields) hint=\"fuser -v $LOCK_FILE\""
    exit 3
  fi
fi

# #564: on a repository where several agents push to main, a checkout is behind within the
# hour, and rejecting every behind-only cycle turned ordinary drift into a stall. Do the
# human's `git merge --ff-only origin/main` deterministically, but only when nothing can be
# lost (main, clean tree, nothing ahead, no cycle holding the lock). A refusal is not fatal:
# the strict gate below still owns the decision and prints the remedy.
if [[ "${LACLAUGPT_AI26_AUTO_UPDATE:-1}" != "0" ]]; then
  "$PY" -m laclaugpt_data_analysis.deploy_update --path "$ROOT_DIR" --lock-file "$LOCK_FILE" \
    || log "WARNING: automatic checkout update failed; the strict drift gate decides next"
fi

# Verify the deployed code before check-only success or task claims.
# LACLAUGPT_DEPLOYMENT_STRICT=0 bypasses strict drift gate (e.g. during dev pushes)
if [[ "${LACLAUGPT_DEPLOYMENT_STRICT:-1}" == "1" ]]; then
  "$PY" -m laclaugpt_data_analysis.deploy_drift --strict --path "$ROOT_DIR" --quiet || fail "Analysis checkout failed deployment verification at $ROOT_DIR; inspect git status and fast-forward main safely outside cron"
else
  log "INFO: skipping strict deployment verification (LACLAUGPT_DEPLOYMENT_STRICT=0)"
fi
# Collection and Visualization are independent services; drift there is warning-only.
"$PY" -m laclaugpt_data_analysis.deploy_drift --quiet || log "WARNING: sibling drift reporting failed"

if (( CHECK_ONLY )); then
  TICK_STAGE="check"
  log "preflight complete (--check); no tasks claimed"
  exit 0
fi

# --------------------------------------------------------------- run cycle --
RUN_MANIFEST="$PRIVATE_CONFIG_DIR/run-manifest.json"
PRIVATE_CONFIG="$PRIVATE_CONFIG_DIR/analysis.json"
CODEBOOK="$PRIVATE_CONFIG_DIR/codebook.json"
for required in "$RUN_MANIFEST" "$PRIVATE_CONFIG" "$CODEBOOK"; do
  [[ -f "$required" ]] || fail "missing frozen runtime input: $required"
done

mkdir -p "$(dirname "$LOCK_FILE")" "$PRIVATE_CONFIG_DIR/logs"
export LACLAUGPT_AI26_PROGRESS_PATH="$PRIVATE_CONFIG_DIR/logs/ai26-worker-progress.json"

TICK_STAGE="lock"
exec 9>"$LOCK_FILE" || {
  log "AI26 Laskin analysis skipped: lock_unavailable; status=lock_error exit_code=5 site=flock reason=cannot_open_lock_file path=$LOCK_FILE"
  exit 5
}
if ! flock -n 9; then
  log "AI26 Laskin analysis skipped: lock held; status=already_running exit_code=3 site=flock $(lock_holder_fields) hint=\"fuser -v $LOCK_FILE\""
  exit 3
fi

cd "$ROOT_DIR"

# The frozen manifest is a provenance boundary, not a permanent deployment pin.
# A source-changing deploy legitimately makes it stale. Cron must repair that
# boundary deliberately before work starts, while holding the same lock as the
# worker so no cycle can observe a half-refreshed runtime.
RUNTIME_STATE=$("$PY" - "$RUN_MANIFEST" <<'PY'
import json
import sys
from pathlib import Path

from laclaugpt_data_analysis.distributed_worker import _runtime_public_git_sha, _source_tree_sha256

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(json.dumps({
    "manifest_git": str(manifest.get("public_git_sha") or ""),
    "manifest_tree": str(manifest.get("source_tree_sha256") or ""),
    "runtime_git": _runtime_public_git_sha(),
    "runtime_tree": _source_tree_sha256(),
}, sort_keys=True))
PY
)
MANIFEST_GIT=$(printf '%s' "$RUNTIME_STATE" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["manifest_git"])')
MANIFEST_TREE=$(printf '%s' "$RUNTIME_STATE" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["manifest_tree"])')
RUNTIME_GIT=$(printf '%s' "$RUNTIME_STATE" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["runtime_git"])')
RUNTIME_TREE=$(printf '%s' "$RUNTIME_STATE" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["runtime_tree"])')

if [[ "$MANIFEST_TREE" != "$RUNTIME_TREE" || "$MANIFEST_GIT" != "$RUNTIME_GIT" ]]; then
  PUBLIC_CODEBOOK=${LACLAUGPT_AI26_PUBLIC_CODEBOOK:-"$ROOT_DIR/codebooks/public/ai26_v2.yaml"}
  PRIVATE_OVERLAY=${LACLAUGPT_AI26_PRIVATE_OVERLAY:-"$PRIVATE_CONFIG_DIR/codebooks/ai26_overlay.yaml"}
  FREEZE_BIN="$ROOT_DIR/.venv/bin/laclaugpt-freeze-ai26"
  [[ -x "$FREEZE_BIN" ]] || fail "stale manifest detected but freeze command not found: $FREEZE_BIN"
  [[ -f "$PUBLIC_CODEBOOK" ]] || fail "stale manifest detected but public AI26 codebook not found: $PUBLIC_CODEBOOK"

  log "AI26 manifest stale; re-freezing before scheduled analysis manifest_git=$MANIFEST_GIT runtime_git=$RUNTIME_GIT manifest_tree=$MANIFEST_TREE runtime_tree=$RUNTIME_TREE"
  FREEZE_ARGS=(
    --private-root "$PRIVATE_CONFIG_DIR"
    --public-codebook "$PUBLIC_CODEBOOK"
    --analysis-config "$PRIVATE_CONFIG"
    --run-id "$LACLAUGPT_RUN_ID"
    --model "$LACLAUGPT_LLM_MODEL"
    --public-git-sha "$RUNTIME_GIT"
  )
  if [[ -f "$PRIVATE_OVERLAY" ]]; then
    FREEZE_ARGS+=(--private-overlay "$PRIVATE_OVERLAY")
  fi
  "$FREEZE_BIN" "${FREEZE_ARGS[@]}" >/dev/null
  log "AI26 manifest re-frozen for scheduled analysis git=$RUNTIME_GIT tree=$RUNTIME_TREE"
fi

TICK_STAGE="worker"
CYCLE_STARTED="$(date -Iseconds --utc 2>/dev/null || date -u +'%Y-%m-%dT%H:%M:%SZ')"
log "AI26 Laskin analysis start run=$LACLAUGPT_RUN_ID max_tasks=$MAX_TASKS cycle_max_seconds=$CYCLE_MAX_SECONDS mode=$RUN_MODE debug=${LACLAUGPT_DEBUG:-0}"

# Wall-clock ceiling (issue #332). ``timeout`` runs the worker in its own
# process group and signals the WHOLE group, so a worker's threads and any
# subprocess it spawned die with it — a bare SIGTERM to the worker can leave a
# grandchild holding the lock. --kill-after guarantees termination even if the
# worker ignores SIGTERM while blocked in a syscall.
#
# Exit codes: 124 = the ceiling elapsed, 137 = SIGKILL fallback. Both are
# distinct from the worker's own statuses, so monitoring can tell a timeout
# from a task failure. A timeout is recorded as worker_status=124 and flows
# into the existing non-zero exit path.
set +e
# `setsid` gives the worker its own process group, so a wrapper that is killed can still
# take the whole group down (`kill -- -PGID`). `9>&-` closes the inherited flock descriptor
# in the child: without it, an orphaned worker keeps the advisory lock forever, which is
# exactly the state #554 describes. Both are belt and braces; either alone would have prevented it.
setsid timeout --signal=TERM --kill-after="${CYCLE_KILL_GRACE_SECONDS}s" "${CYCLE_MAX_SECONDS}s" \
  "$ROOT_DIR/.venv/bin/laclaugpt-analysis-worker" \
  --run-manifest "$RUN_MANIFEST" \
  --private-config "$PRIVATE_CONFIG" \
  --codebook "$CODEBOOK" \
  --worker-id "laskin-cron-${HOSTNAME:-unknown}" \
  --seed-ready \
  --reclaim-idle-ms "$RECLAIM_IDLE_MS" \
  --max-tasks "$MAX_TASKS" 9>&- &
WORKER_GROUP_PID=$!
# The pid file is what `--force-unlock` verifies before signalling anything.
printf '%s %s\n' "$WORKER_GROUP_PID" "$$" > "$LOCK_PID_FILE"
wait "$WORKER_GROUP_PID"
WORKER_STATUS=$?
WORKER_GROUP_PID=""
rm -f "$LOCK_PID_FILE"
set -e
if [[ "$WORKER_STATUS" -eq 124 ]]; then
  log "AI26 Laskin analysis CYCLE CEILING exceeded after ${CYCLE_MAX_SECONDS}s; worker terminated by TERM (then KILL after ${CYCLE_KILL_GRACE_SECONDS}s). Pending tasks are left for safe reclaim on a later cycle; see issue #332."
elif [[ "$WORKER_STATUS" -eq 137 ]]; then
  log "AI26 Laskin analysis worker was SIGKILLed after the ${CYCLE_MAX_SECONDS}s ceiling (watchdog escalation or external SIGKILL); see issue #332."
elif [[ "$WORKER_STATUS" -eq 75 ]]; then
  # #569: the model endpoint refused the work for want of GPU capacity. The cycle ended early on
  # purpose rather than paying the scheduler timeout on every task until the ceiling; the queue keeps
  # the work and the next seed pass defers those tasks for LACLAUGPT_AI26_CAPACITY_BACKOFF_MINUTES.
  log "AI26 Laskin analysis PROVIDER UNAVAILABLE (exit 75): the model endpoint has no capacity for this model. Cycle ended early; work is retained and deferred. This is an endpoint/GPU condition, not a document or pipeline failure."
fi
REPORT_STATUS="not-run"
FINAL_STATUS=$WORKER_STATUS

# Periodic reports are part of the Phase 1 runtime contract. Recomputing the
# latest completed window on every successful hourly tick is safe because the
# report command upserts stable report identities. Report-stage failures use
# exit 4 so monitoring can distinguish them from worker/task failures.
if [[ "$WORKER_STATUS" -eq 0 && "${LACLAUGPT_PERIODIC_REPORTS:-1}" != "0" ]]; then
  REPORT_BIN="$ROOT_DIR/.venv/bin/laclaugpt-phase1-laskin-report"
  if [[ -x "$REPORT_BIN" ]]; then
    log "AI26 Phase 1 periodic report start run=$LACLAUGPT_RUN_ID report_max_seconds=$REPORT_MAX_SECONDS"
    # Same watchdog semantics as the worker (issue #360, cf. #332): the ceiling
    # runs the report in its own process group so its threads and subprocesses die
    # with it, and --kill-after guarantees termination even if it ignores SIGTERM
    # while blocked in a syscall. A breach is a report failure, not a worker one.
    set +e
    timeout --signal=TERM --kill-after="${CYCLE_KILL_GRACE_SECONDS}s" "${REPORT_MAX_SECONDS}s" \
      "$REPORT_BIN" --run-id "$LACLAUGPT_RUN_ID" 9>&-
    REPORT_STATUS=$?
    set -e
    if [[ "$REPORT_STATUS" -eq 124 ]]; then
      log "AI26 Phase 1 periodic report CEILING exceeded after ${REPORT_MAX_SECONDS}s; terminated by TERM (then KILL after ${CYCLE_KILL_GRACE_SECONDS}s). The next tick recomputes the same window; see issue #360."
    elif [[ "$REPORT_STATUS" -eq 137 ]]; then
      log "AI26 Phase 1 periodic report was SIGKILLed after the ${REPORT_MAX_SECONDS}s ceiling (watchdog escalation); see issue #360."
    fi
    REPORT_DEGRADED=0
    if [[ "$REPORT_STATUS" -eq 124 || "$REPORT_STATUS" -eq 137 ]]; then
      REPORT_DEGRADED=1
      log "AI26 Phase 1 periodic report degraded status=$REPORT_STATUS; worker cycle is graded healthy (#416)"
    fi
    if [[ "$REPORT_STATUS" -ne 0 && "$REPORT_DEGRADED" -eq 0 ]]; then
      log "AI26 Phase 1 periodic report failed status=$REPORT_STATUS"
      FINAL_STATUS=4
    elif [[ "$REPORT_DEGRADED" -eq 0 ]]; then
      log "AI26 Phase 1 periodic report end status=0"
    fi
  else
    REPORT_STATUS="missing"
    log "AI26 Phase 1 periodic report command missing: $REPORT_BIN"
    FINAL_STATUS=4
  fi
elif [[ "${LACLAUGPT_PERIODIC_REPORTS:-1}" == "0" ]]; then
  REPORT_STATUS="disabled"
fi

TICK_STAGE="complete"
log "AI26 Laskin analysis end worker_status=$WORKER_STATUS report_status=$REPORT_STATUS status=$FINAL_STATUS"
exit "$FINAL_STATUS"
