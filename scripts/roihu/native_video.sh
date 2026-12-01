#!/usr/bin/env bash
# Separate vLLM runtime, exactly as in the EP24 step 3 environment.
set -euo pipefail
module --force purge
module load python-vllm
module load gcc/14.3.0 ffmpeg
unset PYTHONPATH PYTHONHOME
: "${LACLAUGPT_ROIHU_VLLM_VENV:?point to the existing EP24 Step 3 venv}"
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
exec "$LACLAUGPT_ROIHU_VLLM_VENV/bin/python" "$ROOT/scripts/roihu/native_video.py" "$@"
