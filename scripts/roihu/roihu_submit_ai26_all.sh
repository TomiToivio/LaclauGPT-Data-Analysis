#!/usr/bin/env bash
# Submit the AI26 analysis backlog on CSC Roihu, alongside Laskin (issue #591).
#
# One command, from a configured Roihu checkout:
#
#     git pull --ff-only
#     bash scripts/roihu/roihu_submit_ai26_all.sh
#
# The worker is the same `laclaugpt-analysis-worker` Laskin runs: it claims durable tasks from the
# shared coordination layer, writes canonical results to the shared MongoDB and exits when its
# bound is reached. Nothing here is a second pipeline, and nothing here replaces Laskin.
#
# AI26 is text-only (#450, #491): this script requires no Allas/S3 configuration and never asks for
# one. Private settings live in a mode-600 environment file outside Git; this script names the
# variables it needs and prints only their presence.
#
# Exit codes: 0 submitted (or a clean dry run), 2 configuration/preflight refusal,
#             3 duplicate jobs already queued.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: roihu_submit_ai26_all.sh [options]

  --dry-run            preflight and print the plan; submit nothing
  --production         allow a non-test run id (default refuses anything but roihu-test-*)
  --tasks N            tasks per worker job (default: LACLAUGPT_MAX_TASKS or 10)
  --concurrency N      worker jobs to submit (default: 1, max 8)
  --time HH:MM:SS      Slurm time limit per job (default 02:00:00)
  --partition NAME     Slurm partition (default: LACLAUGPT_ROIHU_PARTITION or gpumedium)
  --account NAME       Slurm billing account (default: LACLAUGPT_ROIHU_ACCOUNT or unset)
  --env-file PATH      private environment file (default: data/config/ai26/roihu.env)
  --force              submit even when AI26 worker jobs are already queued
  -h, --help           this text
USAGE
}

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
DRY_RUN=0
PRODUCTION=0
TASKS=${LACLAUGPT_MAX_TASKS:-10}
CONCURRENCY=1
TIME_LIMIT="02:00:00"
PARTITION=${LACLAUGPT_ROIHU_PARTITION:-gpumedium}
ACCOUNT=${LACLAUGPT_ROIHU_ACCOUNT:-}
ENV_FILE=${LACLAUGPT_ENV_FILE:-$ROOT_DIR/data/config/ai26/roihu.env}
FORCE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --production) PRODUCTION=1 ;;
    --tasks) TASKS=${2:?}; shift ;;
    --concurrency) CONCURRENCY=${2:?}; shift ;;
    --time) TIME_LIMIT=${2:?}; shift ;;
    --partition) PARTITION=${2:?}; shift ;;
    --account) ACCOUNT=${2:?}; shift ;;
    --env-file) ENV_FILE=${2:?}; shift ;;
    --force) FORCE=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

fail() { echo "refused: $*" >&2; exit 2; }

[[ -f "$ENV_FILE" ]] || fail "private environment file not found: $ENV_FILE (see docs/AI26_ROIHU_FULL_PIPELINE.md)"
perms=$(stat -c %a "$ENV_FILE")
[[ "$perms" =~ ^(600|400)$ ]] || fail "set $ENV_FILE permissions to 600 or 400, found $perms"

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

: "${LACLAUGPT_PRIVATE_CONFIG_DIR:?set LACLAUGPT_PRIVATE_CONFIG_DIR in $ENV_FILE}"
: "${LACLAUGPT_RUN_ID:?set LACLAUGPT_RUN_ID in $ENV_FILE}"
: "${LACLAUGPT_MONGODB_URI:?set LACLAUGPT_MONGODB_URI in $ENV_FILE}"
: "${LACLAUGPT_REDIS_URL:?set LACLAUGPT_REDIS_URL in $ENV_FILE}"

# AI26 only. A worker that cannot name its project must not be submitted at all.
PROJECT=${LACLAUGPT_PROJECT_ID:-ai26}
[[ "$PROJECT" == "ai26" ]] || fail "only AI26 may be submitted here, got project_id=$PROJECT"

# A shared run id means shared task namespaces; make production an explicit choice.
if [[ $PRODUCTION -eq 0 && "$LACLAUGPT_RUN_ID" != roihu-test-* ]]; then
  fail "run id '$LACLAUGPT_RUN_ID' is not a roihu-test-* id; pass --production to submit it deliberately"
fi

# Text-only: an Allas/S3 variable is not required, and asking for one would resurrect a dependency
# that issue #491 removed. Report its absence rather than failing on it.
if [[ -n "${LACLAUGPT_S3_BUCKET:-}" ]]; then
  echo "note: LACLAUGPT_S3_BUCKET is set but AI26 text-only collection does not use it" >&2
fi

VENV=${LACLAUGPT_ROIHU_VENV:-}
if [[ -z "$VENV" || ! -x "$VENV/bin/python" ]]; then
  fail "LACLAUGPT_ROIHU_VENV must point at a prepared virtualenv (bash scripts/roihu/install_ai26.sh)"
fi

for f in run-manifest.json analysis.json codebook.json; do
  [[ -r "$LACLAUGPT_PRIVATE_CONFIG_DIR/$f" ]] || fail "missing private $f in $LACLAUGPT_PRIVATE_CONFIG_DIR"
done

WORKER_SBATCH="$ROOT_DIR/scripts/roihu/ai26_worker.sbatch.example"
[[ -f "$WORKER_SBATCH" ]] || fail "missing worker submission template: $WORKER_SBATCH"

SBATCH_BIN=${LACLAUGPT_SBATCH:-sbatch}
SQUEUE_BIN=${LACLAUGPT_SQUEUE:-squeue}
JOB_NAME_PREFIX="ai26-analysis"

if [[ $DRY_RUN -eq 0 ]]; then
  command -v "$SBATCH_BIN" >/dev/null 2>&1 || fail "sbatch not found on PATH (not a Slurm submit host?)"

  # Service reachability, bounded. A silent fallback to a local database is exactly what the issue
  # forbids, so this fails closed.
  "$VENV/bin/python" - <<'PY' || fail "shared MongoDB/Redis are not reachable from this submit host"
import os
import sys

from pymongo import MongoClient

try:
    MongoClient(os.environ["LACLAUGPT_MONGODB_URI"], serverSelectionTimeoutMS=8000).admin.command("ping")
except Exception as exc:  # noqa: BLE001
    print(f"mongo unreachable: {type(exc).__name__}", file=sys.stderr)
    raise SystemExit(1)
print("mongo reachable")
PY
fi

# Duplicate guard: the worker is bounded, so two active jobs on the same run id would split the same
# queue rather than double throughput. Refuse instead of guessing.
if [[ $DRY_RUN -eq 0 && $FORCE -eq 0 ]] && command -v "$SQUEUE_BIN" >/dev/null 2>&1; then
  running=$("$SQUEUE_BIN" -h -o "%j" 2>/dev/null | grep -c "^${JOB_NAME_PREFIX}" || true)
  if [[ "${running:-0}" -gt 0 ]]; then
    echo "refused: $running ${JOB_NAME_PREFIX} job(s) already queued; pass --force to add workers anyway" >&2
    exit 3
  fi
fi

cat <<PLAN
AI26 → Roihu submission plan
  repository      : $ROOT_DIR
  git revision    : $(git -C "$ROOT_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)
  project / run   : $PROJECT / $LACLAUGPT_RUN_ID
  worker script   : $WORKER_SBATCH
  venv            : $VENV
  partition       : $PARTITION${ACCOUNT:+ (account $ACCOUNT)}
  jobs / tasks    : $CONCURRENCY job(s) × $TASKS task(s)
  time limit      : $TIME_LIMIT
  text-only       : no Allas/S3 required
PLAN

if [[ $DRY_RUN -eq 1 ]]; then
  echo "dry run: nothing submitted"
  exit 0
fi

export LACLAUGPT_MAX_TASKS=$TASKS
jids=()
for i in $(seq 1 "$CONCURRENCY"); do
  jid=$("$SBATCH_BIN" --parsable --job-name="${JOB_NAME_PREFIX}-${LACLAUGPT_RUN_ID:0:8}-$i" \
      --partition "$PARTITION" ${ACCOUNT:+--account "$ACCOUNT"} --time "$TIME_LIMIT" \
      "$WORKER_SBATCH")
  jids+=("$jid")
  echo "submitted job $jid (${i}/${CONCURRENCY})"
done

echo
echo "monitor: squeue -u \$USER --format='%.10i %.24j %.2t %.10M %.6D %R'"
echo "logs   : slurm-<jobid>.out in the submit directory"
echo "stop   : scancel ${jids[*]}"
