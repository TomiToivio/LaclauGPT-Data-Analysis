# Stage 1 deployment preparation

This increment provides **offline-tested infrastructure**, not a running worker.
The prior local test runner must be accepted before enabling production jobs.

## Routing and claims

`worker_claims.py` accepts the normalized input contract, with explicit project
and typed attachment list (empty list for known text-only records). Unknown
metadata is not treated as text-only. Laskin may claim only known non-video
records; Roihu may claim video records. EP24 is excluded. The code intentionally
does not adapt arbitrary legacy collection shapes or infer media from URLs.

The Mongo document receives additive internal `stage1_execution` metadata
(state, profile, random lease token, expiry, attempt count, timestamps).
There is no backfill or schema-version replacement; absent metadata means not
yet claimed. A conditional atomic update fences claims, and only the unexpired
token holder can publish a validated Stage 1 result. Existing annotations and
module-local ready/exported fields are not replaced. Expired/exhausted jobs
require monitoring; production integration must provide bounded execution
within the lease or a reviewed renewal mechanism. Redis is coordination, not
an ownership authority. Do not mark the entire Analysis module ready just
because Stage 1 completed.

## Roihu connectivity smoke job

Use the authorized workstation/NooPunk with its existing FirecREST configuration.
Follow [CSC FirecREST](https://docs.csc.fi/supercomputing/firecrest/) and
[CSC PyFirecREST tutorial](https://docs.csc.fi/support/tutorials/pyfirecrest/).
Do not transfer tokens to third-party systems. Account, partition and remote
paths are operator-supplied. Keep the approved checkout and dependencies
(pymongo, redis) on Roihu; configure the protected environment file there, mode
600, with MongoDB and Redis credentials for a dedicated probe namespace.
Do not pass those credentials via FirecREST job environment.

From the authorized workstation, set STAGE1_CHECKOUT, STAGE1_PYTHON,
STAGE1_REVISION (reviewed commit), and STAGE1_ENV_FILE to the actual Roihu paths
and revision. Install PyFirecREST there. Run:

```sh
python multimodality/submit_roihu_smoke.py \
  --account YOUR_ACCOUNT --partition YOUR_TEST_PARTITION \
  --system cpu --work-dir YOUR_ROIHU_DIRECTORY \
  --receipt data/multimodality/roihu-connectivity-receipt.json
```

This defaults to a dry run. Add `--submit` only after review and valid access.
The receipt prevents accidental blind resubmission; if submission outcome is
uncertain, reconcile with FirecREST job metadata before any new attempt.
Use the existing FirecREST MCP job_info/job_metadata and read_file/download
to inspect Slurm stdout/stderr. The job tests actual compute-node MongoDB
ping + dedicated record insert/read/delete and Redis ping + ephemeral key
set/read/delete, reporting only success/failure classes. It does not process
research data or start vLLM. A GPU-node probe may use the approved GPU test
partition and `--system gpu`; add site-appropriate GPU resource directives
after verifying allocation requirements. Do not claim GPU connectivity from a
CPU-only test.

No public database port changes. Verify authorized private routing, ACLs and
TLS before a live test. A failing probe does not imply the service is down.

## Remaining production gates

- Actual localhost AI26/FI27 test with approved footage and Qwen Cloud.
- Existing minimal input adapter to normalized records, reviewed worker
  invocation and lease renewal/retry/monitoring integration.
- vLLM video adapter and smoke batch on GPU, configured ASR/text/image
  backends; do not silently point cloud-only ASR at vLLM.
- Near-real-time Laskin cron with a reviewed non-video worker, lock, bounded
  runtime and private monitoring. Do not install a cron for an unfinished
  worker. NooPunk reports health after deployment.
- Verify actual end-to-end MongoDB handoff and cross-module result contract.
