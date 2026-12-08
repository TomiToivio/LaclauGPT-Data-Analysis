#!/usr/bin/env bash
# Shared AI26 worker submission, separate from the historical isolated test.
set -euo pipefail
umask 077
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
ENV_FILE=${LACLAUGPT_ROIHU_ENV_FILE:-${LACLAUGPT_PRIVATE_ROOT:+$LACLAUGPT_PRIVATE_ROOT/analysis/ai26/roihu.env}}
case "${1:-}" in
  --help|-h) echo "Usage: bash scripts/roihu_submit_ai26_all.sh [--dry-run]"; exit 0;;
  --dry-run|"") ;;
  *) echo "Unknown option" >&2; exit 2;;
esac
[[ -n "$ENV_FILE" && -f "$ENV_FILE" && $(stat -c %a "$ENV_FILE") =~ ^(400|600)$ ]] || {
  echo "Configure a protected AI26 Roihu environment file first" >&2; exit 2;
}
ENV_FILE=$(realpath "$ENV_FILE")
set -a
source "$ENV_FILE"
set +a
: "${LACLAUGPT_PROJECT_ID:?}" "${LACLAUGPT_RUN_ID:?}" "${LACLAUGPT_PRIVATE_CONFIG_DIR:?}"
: "${LACLAUGPT_MONGODB_URI:?}" "${LACLAUGPT_MONGODB_DATABASE:?}" "${LACLAUGPT_REDIS_URL:?}"
: "${CSC_PROJECT:?}" "${LACLAUGPT_ROIHU_OLLAMA_BIN:?}"
[[ "$LACLAUGPT_PROJECT_ID" == ai26 && "$LACLAUGPT_RUN_ID" != roihu-test-* ]] || {
  echo "Only the shared AI26 run is allowed" >&2; exit 2;
}
# Explicit operator confirmation after deploying the lease-enabled Laskin worker.
[[ "${LACLAUGPT_AI26_SHARED_LEASE:-0}" == 1 ]] || {
  echo "Enable shared leases on Laskin and Roihu before submission" >&2; exit 2;
}
[[ "$CSC_PROJECT" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 2
PARTITION=${LACLAUGPT_ROIHU_PARTITION:-gpumedium}
JOB_NAME=ai26-shared-roihu
LOG_DIR="$ROOT/data/logs/roihu-ai26"
REV=$(git -C "$ROOT" rev-parse HEAD)
WORKTREE="$ROOT/data/roihu-checkouts/$REV"
if [[ "${1:-}" == --dry-run ]]; then
  echo "Plan: $JOB_NAME, revision $REV, partition $PARTITION; all canonical text stages, one GPU, shared MongoDB/Redis; no submission"
  exit 0
fi
command -v sbatch >/dev/null
command -v squeue >/dev/null
command -v flock >/dev/null
mkdir -p "$LOG_DIR" "$ROOT/data/roihu-checkouts"
exec 9>"$ROOT/data/roihu-checkouts/submit.lock"
flock -n 9 || { echo "Another submission is in progress"; exit 3; }
active=$(squeue -h -u "$(id -un)" -n "$JOB_NAME" -o '%i')
[[ -z "$active" ]] || { echo "Already active: $active"; exit 0; }
[[ -x "$LACLAUGPT_ROIHU_OLLAMA_BIN" ]] || { echo "Configured Ollama executable missing"; exit 2; }
if [[ ! -d "$WORKTREE" ]]; then
  git -C "$ROOT" worktree add --detach "$WORKTREE" "$REV"
fi
# Bootstrap on login node; compute nodes need not contact package indexes.
(
  cd "$WORKTREE"
  module --force purge
  module load "${LACLAUGPT_ROIHU_PYTHON_MODULE:-python-pytorch}"
  unset PYTHONPATH PYTHONHOME
  export LACLAUGPT_STORAGE=distributed LACLAUGPT_DATA_BACKEND=mongodb LACLAUGPT_CACHE_BACKEND=redis
  if [[ "${LACLAUGPT_AI26_LIVE_SCHEDULING:-0}" == 1 ]]; then
    export LACLAUGPT_AI26_LIVE_ROUTE=${LACLAUGPT_AI26_LIVE_ROUTE:-video-first}
  fi
  if [[ "${LACLAUGPT_AI26_LIVE_ROUTE:-legacy}" == video-first ]]; then
    export LACLAUGPT_OBJECT_BACKEND=s3 LACLAUGPT_OBJECT_STORE_REQUIRED=1
  else
    export LACLAUGPT_OBJECT_BACKEND=local LACLAUGPT_OBJECT_STORE_REQUIRED=0
  fi
  mkdir -p data
  python -m venv --system-site-packages data/venv-roihu
  data/venv-roihu/bin/python -m pip install -e '.[remote,ollama,analysis,rdf]'
  data/venv-roihu/bin/python -m laclaugpt_data_analysis.roihu_shared_preflight
)
# Pin code for the lifetime of the allocation, even if the original checkout changes.
export LACLAUGPT_ROIHU_ENV_FILE="$ENV_FILE"
export LACLAUGPT_ROIHU_CHECKOUT="$WORKTREE"
job=$(sbatch --parsable --account="$CSC_PROJECT" --partition="$PARTITION" \
  --export="LACLAUGPT_ROIHU_ENV_FILE=$ENV_FILE,LACLAUGPT_ROIHU_CHECKOUT=$WORKTREE" \
  --job-name="$JOB_NAME" --output="$LOG_DIR/%j.log" --chdir="$WORKTREE" \
  "$WORKTREE/scripts/roihu/ai26_shared_worker.sbatch")
echo "Submitted AI26 worker job $job; monitor with squeue -j ${job%%;*}"
