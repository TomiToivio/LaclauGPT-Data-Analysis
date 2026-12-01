# AI26 TikTok pilot on CSC Roihu (#650)

This is a convenience sample, excluded from the ordinary AI26 worker and its
production result namespace. It is not a representative sample.

## Collection contract

Use project `ai26`, platform `tiktok`, collection ID
`ai26_tiktok_multimodal_test` in the canonical Mongo row and handoff, and
`source.raw_metadata.collection_id` in portable records. Collection #568
must not publish readiness until its video is durably uploaded. The existing
media runner supplies `content.media_references[]` with kind video,
`object_ref` (private s3 URI), SHA-256 `checksum`, and
`metadata.byte_size` and `metadata.download_status=completed`.
The handoff must be `status=ready, reason=media_ready`. Analysis downloads
and rehashes the bytes before interpretation; a local-only path is refused.
Use the distinct pilot collection, not the normal AI26 caption-only route.

## Install / submit

Use the existing model cache, Ollama binary and native video vLLM environment
from the EP24 Roihu deployment, not EP24 data. Follow
[ROIHU_EP24_MODELS.md](ROIHU_EP24_MODELS.md) to prepare a private environment
and dedicated frozen AI26 analysis/codebook directory. Set the run ID to
`roihu-test-tiktok-pilot-01` (keep the same ID to resume the same frozen
revision), `LACLAUGPT_MAX_TASKS=5`, and explicitly set
`media_analysis_enabled`, `frame_analysis_enabled`,
`video_analysis_enabled` and the existing DNA enablement in analysis.json.
The batch selects the pilot collection automatically.

```bash
git pull --ff-only
export LACLAUGPT_ENV_FILE="$PWD/data/config/ai26/roihu-pilot.env"
# Set LACLAUGPT_ROIHU_VENV to the same path as in the private env.
export LACLAUGPT_ROIHU_VENV="$PWD/data/venv-roihu"
bash scripts/roihu/install_ai26.sh --check
bash scripts/roihu/install_ai26.sh
module load allas
allas-conf
LACLAUGPT_DRY_RUN=1 bash scripts/roihu/ai26_ep24_models.sbatch
mkdir -p data/logs
sbatch --account="$CSC_PROJECT" --output=data/logs/roihu-pilot-%j.out scripts/roihu/ai26_ep24_models.sbatch
squeue -u "$USER"
```

Set CSC_PROJECT to your actual allocation. Pilot runs require a running local
ARM64 Slurm job as checked through scontrol, plus the explicit Roihu runtime
profile and isolated namespace. This is an operational guard, not a security
boundary against an administrator; restrict Redis/Mongo credentials and ACLs
to trusted deployments. Do not share the pilot namespace with Laskin.

## Known remaining acceptance gaps

The existing canonical worker does not yet orchestrate ASR, full SNA and RDF
for this profile. The job tests frame/video and canonical record processing;
do not count it as completed steps 0–9. The producer readiness and namespace
contract needs live verification against Collection #568. No cluster
allocation or credentials were available for the integration test. Audit
per-stage outputs in the isolated Mongo result collection and Slurm logs
rather than assuming successful job exit proves scientific completeness.
