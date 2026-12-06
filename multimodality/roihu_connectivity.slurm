#!/usr/bin/env bash
# Submit from the authorized FirecREST workstation using its configured account
# and test partition. This is a connectivity smoke job, not a video worker.
#SBATCH --job-name=multimodality-connectivity
#SBATCH --time=00:03:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
set -euo pipefail
umask 077
: "${STAGE1_CHECKOUT:?set approved checkout path}"
: "${STAGE1_PYTHON:?set approved Python executable}"
: "${STAGE1_REVISION:?set reviewed commit SHA}"
: "${STAGE1_ENV_FILE:?set protected host-local environment file}"
cd "$STAGE1_CHECKOUT"
[[ "$(git rev-parse HEAD)" == "$STAGE1_REVISION" ]]
[[ -z "$(git status --porcelain --untracked-files=no)" ]]
[[ "$(stat -c '%a' "$STAGE1_ENV_FILE")" == 600 ]]
set -a
# shellcheck disable=SC1090
source "$STAGE1_ENV_FILE"
set +a
echo "stage1 connectivity job=${SLURM_JOB_ID:-unknown}"
timeout --kill-after=5s 90s "$STAGE1_PYTHON" -u multimodality/connectivity_probe.py --write-test
