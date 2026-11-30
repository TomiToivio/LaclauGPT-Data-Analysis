# AI26 shared Laskin + Roihu worker (issue #591)

This is a new **opt-in** shared-run launcher. The existing isolated Roihu test
and Laskin cron remain available. Never use the isolated test run ID for this
deployment. Collection and Visualization keep using the canonical shared MongoDB
records/results; Redis coordinates work. No Allas or media processing is needed.

## Initial setup (private, once)

The active worker currently enforces `gemma4:12b` via the Ollama provider.
Do not alias a different vLLM model to that name: it would falsify provenance.
An ARM64/GPU-compatible Ollama executable and an already provisioned identical
model are prerequisites; Roihu has not been verified to provide these.
The Multimodal-Analysis Roihu patterns used here are module setup, pinned
checkout, job-local inference, Slurm resources, logs and resumable jobs. Its
EP24 step scripts, model IDs, allocation and Allas settings are intentionally
not reused. A verified vLLM provider/model mapping is separate outstanding work.

Configure a protected (0400/0600) `roihu.env` in the approved private
`LaclauGPT-Private/analysis/ai26` runtime configuration, or point
`LACLAUGPT_ROIHU_ENV_FILE` to it. Do not commit secrets even in the private
repository. Required variable names:

- `CSC_PROJECT`, optional `LACLAUGPT_ROIHU_PARTITION` (default gpumedium)
- `LACLAUGPT_PROJECT_ID=ai26`, `LACLAUGPT_RUN_ID` (same as Laskin)
- `LACLAUGPT_PRIVATE_CONFIG_DIR` (same frozen analysis.json, codebook.json,
  run-manifest.json contents as Laskin; fresh for the same source tree)
- `LACLAUGPT_MONGODB_URI`, `LACLAUGPT_MONGODB_DATABASE`,
  `LACLAUGPT_REDIS_URL`, optional same `LACLAUGPT_REDIS_KEY_PREFIX`
- `LACLAUGPT_ROIHU_OLLAMA_BIN`, `OLLAMA_MODELS`, optional
  `LACLAUGPT_ROIHU_PYTHON_MODULE` (default python-pytorch)
- optional `LACLAUGPT_MAX_TASKS` (25), `LACLAUGPT_RECLAIM_IDLE_MS` (300000)
- identical effective generation settings on both hosts

**Before enabling production:** deploy the same reviewed code and frozen
manifest on Laskin, let its previous bounded cycle finish, then enable
`LACLAUGPT_AI26_SHARED_LEASE=1` in both private environments. Do not interrupt
Laskin or run an old, unleased worker concurrently. Confirm the credentials
only authorize AI26 and the two workers point to the identical MongoDB/Redis
namespace and manifest. Verify identical generation fingerprint/model revision.
Do not expose either database publicly. Both workers must run through their
hard-deadline wrappers. Use the shared-run flag only after these checks.

## Submission and operation

```bash
git pull --ff-only
bash scripts/roihu_submit_ai26_all.sh --dry-run
bash scripts/roihu_submit_ai26_all.sh
```

The dry run is a local configuration/plan check; no network or Slurm calls.
Submission checks for a currently active named job and serializes local
submissions with flock. Slurm resources default to one GH200, 8 CPU cores,
48 GB and four hours; verify allocation/partition eligibility before use.
A detached worktree pins the submitted revision. The launcher installs the current
package into its own ARM64 module-based environment on the login node, verifies
frozen inputs, MongoDB and Redis before submission and repeats this check on the compute node. The job starts a job-local model, then invokes
the existing canonical worker. Dependency ranges are not a complete lock;
record the tested environment before production acceptance. Model availability is checked within the allocation, before queue consumption.
Use `squeue -j JOBID`, `sacct -j JOBID` and private logs under data/ to monitor.
Cancel only the Roihu job with `scancel JOBID`. Resubmit to drain more work;
the default is bounded and does not launch a permanent scheduler.

The worker runs all applicable current registry stages in canonical order for
each record; no independent Slurm stage arrays are needed when all stages run
within one record. Check `python -m laclaugpt_data_analysis.ai26 stages --json`
for the current registry. Media stages remain dormant; DNA/SNA remain experimental.
The durable record result is the checkpoint; unfinished records restart from
the start, not from an invented per-stage checkpoint. Existing result writes
are idempotent. Keep graph publication on the existing designated operator/host
to avoid concurrent graph replacement; Roihu writes canonical analysis outputs.

## Concurrency and limits

The opt-in queue uses a Redis NX lease keyed by stream and handoff identity.
Multiple deliveries (including reclaim) cannot start concurrent analysis of the
same handoff while the lease exists. Busy messages remain pending and retries
can reclaim after expiry. Release follows durable settlement and acknowledgement,
and compares the token atomically. The three-hour fixed lease exceeds the
9000-second cycle watchdog + 30-second kill grace; Laskin refuses an oversized
watchdog when enabled. A killed task can wait up to three hours to become
eligible again. This assumes a healthy Redis primary with stable lease storage,
bounded worker lifetime, identical generation settings, and both wrappers
enabled. It is not distributed fencing against arbitrary process suspension,
Redis failover/data loss, or mixed software generations. Do not claim production
exactly-once processing.

Before enabling this experimentally on real data, exercise two workers in a
private isolated AI26 test namespace: duplicate delivery and lease expiry,
retry, result parity, worker crashes, graph publication, and read-only dashboard
visibility. Record live Slurm IDs, throughput, errors, and deployment revisions
in #591. End-to-end Roihu/Laskin access, private configuration, live model
availability, full per-stage resume and production graph/queue verification
remain outstanding until confirmed by host-capable operators.
