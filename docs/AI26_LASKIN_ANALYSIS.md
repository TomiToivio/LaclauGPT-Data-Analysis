# AI26 analysis on Laskin

**Related Laskin operations documents:** `AI26_LASKIN_ANALYSIS.md` (full runbook) · `AI26_LASKIN_OPERATIONS.md` (drift, failure classes, recovery) · `HERMES_AI26_LASKIN_HANDOFF.md` (agent handoff gate). Start with [`AI26_LASKIN_OPERATIONS.md`](AI26_LASKIN_OPERATIONS.md) for the operational procedure.


Operator guide for the unattended AI26 analysis run on **Laskin**, a Linux
server that drains the distributed analysis queue from cron every ten minutes.

Private settings, credentials and research data never live in this repository.
The real machine configuration lives in the private repository; this guide
describes the public contract and the operator workflow.

```text
Laskin
  cron (every 10 minutes, */10)
    └─ bounded AI26 analysis worker (claims N tasks, then exits)
          ├─ reads ready handoffs from remote MongoDB
          ├─ stages referenced multimodal objects from CSC Allas / S3
          ├─ runs the AI26 stages on Qwen Cloud qwen3.8-flash (LACLAUGPT_LLM_ALLOW_QWENCLOUD=1;
          │     public template default: local Ollama gemma4:12b on :11500)
          └─ persists results + provenance to MongoDB

Collection and the stage watchdog run every 15 minutes (*/15); the pipeline check runs
hourly at :40. The analysis tick is every 10 minutes (*/10).
Shared services: remote MongoDB · remote Redis · CSC Allas/S3 · one ai26 namespace
```

Machine identity is execution provenance. It is never part of scientific source
identity, and Laskin does not create its own database, bucket or codebook.

## Canonical lookup order

Before guessing AI26 settings, inspect:

1. `docs/AI26_REFERENCE_CASE.md`
2. `codebooks/public/ai26_v2.yaml` and `codebooks/public/seed_ai_formations.md`
3. `config/projects/ai26.yaml` — study semantics for this run
4. `config/machines/laskin.yaml` + `config/execution/laskin-cron.yaml`
5. `docs/AI26_DISTRIBUTED_WORKER.md` and `docs/ANALYSIS_RUNTIME.md`
6. private runtime copies under the private root, when authorised

## Layered configuration

The repository composes three independent layers. Keep their responsibilities
separate — do not put study semantics in a machine file or scheduling in a
project file.

| Layer | Public template | Owns |
|---|---|---|
| project | `config/projects/ai26.yaml` | study semantics, codebook/context/prompt selection, stages |
| machine | `config/machines/laskin.yaml` | capability: local Ollama, model, backend roles, paths |
| execution | `config/execution/laskin-cron.yaml` | cadence, bounds, overlap lock, logging |

Effective settings for this run:

```text
project          ai26
machine          laskin (linux-server)
execution        cron
llm mode         qwen-cloud (private env override; template default local-ollama)
model            qwen3.8-flash
endpoint         Qwen Cloud OpenAI-compatible base URL (private env)
records          mongodb      objects  s3      cache  redis
stages           Laclau/Mouffe/Palonen + DNA statement coding + Critical AI
cadence          every 10 minutes (*/10), bounded drain
```

The public machine template keeps cloud disabled and `local-ollama` as its default. On
Laskin the owner authorised `LACLAUGPT_LLM_ALLOW_QWENCLOUD=1` in the private env (Tomi,
2026-12-08 provider contract; preferred on 2027-01-02), which switches the cycle to Qwen
Cloud `qwen3.8-flash` and skips the Ollama preflight; the crontab line states the override
explicitly. A research run still never changes provider mid-corpus: one provider is fixed
for the whole cycle by the env contract.

## Expected private layout

The real runtime lives in the private repository (never committed publicly):

```text
<private-root>/analysis/ai26/
  laskin.env          runtime contract incl. credentials (0600, uncommitted)
  analysis.json       frozen private analysis configuration
  codebook.json       effective merged codebook
  run-manifest.json   hash-bound run manifest
  codebooks/          private overlays
  logs/               operational logs
  run/                lock files
  cache/media-staging/  staged multimodal objects
```

For the current Laskin deployment, operational logs should remain under the
private runtime tree, for example:

```text
/mnt/workspace/LaclauGPT-Private/runtime/ai26/analysis/ai26-laskin-analysis.log
```

## Install

```bash
cd /path/to/LaclauGPT-Data-Analysis
python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[remote,ollama,dev]'
```

`remote` provides MongoDB/Redis/boto3; `ollama` provides the local client. The
`dev` extra is installed on Laskin because the documented verification runs the
full repository test suite and therefore needs the same scientific/RDF test
dependencies as CI.

Verify the checkout before enabling cron:

```bash
.venv/bin/python -m pytest
```

A runtime-only installation may omit `dev` when no repository tests will be run.

## Ollama

Laskin serves the analysis model locally:

```bash
curl -s http://127.0.0.1:11500/api/tags | head -c 200
ollama pull gemma4:12b       # only if the model is missing
```

The wrapper fails fast when the endpoint is unreachable or the model is absent,
so a misconfigured endpoint is caught during preflight rather than mid-corpus.

## Freeze the run

A distributed run is reproducible only if its private inputs are pinned by hash
before any worker starts. Re-freeze whenever the analysis config, the codebook
or the public revision changes:

```bash
.venv/bin/laclaugpt-freeze-ai26 \
  --private-root /path/to/private-root/analysis/ai26 \
  --public-codebook codebooks/public/ai26_v2.yaml \
  --private-overlay /path/to/private-root/analysis/ai26/codebooks/ai26_overlay.yaml \
  --analysis-config /path/to/private-root/analysis/ai26/analysis.json \
  --run-id <shared-run-id> \
  --model gemma4:12b
```

Omit `--private-overlay` when none exists. The tool writes the effective
codebook and a `run-manifest.json` binding project, run, schema, model and the
public Git revision. The worker **fails closed** when any pinned hash disagrees,
so configuration drift is a hard error rather than a silent change of meaning.

For the normal Laskin deployment you should not need to invoke the freeze command
separately after a code update. `scripts/install_ai26_laskin_cron.sh` re-freezes
the deployed run before it installs the cron entry, so the manifest's
`public_git_sha` is refreshed to the checkout being deployed while config and
codebook hashes remain pinned to the effective private inputs.

## Preflight

```bash
.venv/bin/laclaugpt-preflight
```

Reports the composed configuration and sanitized connectivity for MongoDB,
Redis, the object store and Ollama. It never prints credentials or full
authenticated URLs. Exit code `0` is healthy, `2` reports problems.

## Run once

```bash
./scripts/run_ai26_laskin.sh --check          # preflight only, no work claimed
./scripts/run_ai26_laskin.sh --debug --once   # verbose, one bounded cycle
./scripts/run_ai26_laskin.sh --once           # normal bounded cycle
```

The wrapper resolves the repository, loads the **private** environment itself
(cron inherits no interactive shell), verifies Ollama, takes `flock`, runs a
bounded batch and exits. Exit codes:

```text
0   success
2   configuration or preflight failure
3   another tick holds the lock (benign; the previous run is still working)
4   periodic-report stage failed after a successful worker cycle
124 the cycle's wall-clock ceiling elapsed; the worker was terminated
137 the ceiling elapsed and SIGTERM was ignored, so the worker was SIGKILLed
```

A cycle that attempts work and completes none of it exits non-zero, so cron or
monitoring can detect a broken analysis path instead of silently accepting it.

### The cycle wall-clock ceiling (issue #332)

`LACLAUGPT_MAX_TASKS` bounds **how much work** a cycle claims. It never bounded
**how long** a cycle could take — so a single task blocked on an unanswered
socket read could hold the `flock` for hours, starving every later tick (each
exiting `3`, `already running`), while a task sat `pending` in the consumer
group. On 2026-10-09 one cycle held the lock for **6 h 22 m**.

The wrapper now bounds the cycle in wall-clock time:

| Setting | Default | Meaning |
| --- | --- | --- |
| `LACLAUGPT_CYCLE_MAX_SECONDS` | `9000` (150 min) | Ceiling for one cycle. Chosen from measurement, not round numbers: of 495 logged cycles, four **succeeded** above the documented 30–70 min band (110.3, 110.2, 85.7, 74.3 min), so the ceiling must clear the observed healthy maximum (110 min) with margin while still breaking the observed 382-min hang. |
| `LACLAUGPT_CYCLE_KILL_GRACE_SECONDS` | `30` | SIGTERM → SIGKILL grace, so the worker can flush logs before being reaped. |

The `timeout` wrapper signals the worker's whole **process group**, so threads
and spawned subprocesses die with it rather than leaving a grandchild holding
the lock. A termination is recorded in the log as
`… CYCLE CEILING exceeded … worker_status=124`, which is distinct from a task
failure and flows into the existing non-zero exit path (the report stage is
skipped, as for any non-zero worker status).

Termination is **safe**: a killed cycle leaves its Redis message unacknowledged,
so the `--reclaim-idle-ms` lease lets a later cycle reclaim it, and MongoDB's
unique `(project_id, run_id, idempotency_key)` result index keeps the durable
result idempotent. **Never** move the consumer-group cursor backwards to
"recover" a stuck cycle — `XGROUP SETID` can re-process thousands of already
handled entries.

The partner fix lives in the runtime: the S3 and Redis clients now carry finite
connect/read/socket timeouts (`LACLAUGPT_S3_CONNECT_TIMEOUT_SECONDS`,
`LACLAUGPT_S3_READ_TIMEOUT_SECONDS`, `LACLAUGPT_S3_MAX_ATTEMPTS`,
`LACLAUGPT_REDIS_CONNECT_TIMEOUT_SECONDS`, `LACLAUGPT_REDIS_SOCKET_TIMEOUT_SECONDS`).
A blocked read now **raises** and takes the normal retry/dead-letter path
instead of waiting forever — the ceiling is the backstop, not the primary
mechanism.

## Debug mode

```bash
LACLAUGPT_DEBUG=1 ./scripts/run_ai26_laskin.sh --once
```

Debug mode adds operational detail: composed profile, connectivity checks,
selected record, stage transitions with timings, prompt resource id/version/hash,
staging status, model/endpoint, persistence state and final status.

Credentials, tokens and authenticated URLs are redacted by pattern. **Full prompt
and evidence bodies are withheld** even in debug mode because they may contain
research data; emitting them requires the explicit opt-in:

```bash
LACLAUGPT_TRACE=1 LACLAUGPT_DEBUG=1 ./scripts/run_ai26_laskin.sh --once
```

Do not leave trace mode on for scheduled runs.

## Multimodal staging from Allas

Canonical records may reference images, video, audio, frames or transcripts held
in CSC Allas/S3. Before any multimodal model call the worker stages each
referenced object into the private cache:

- an existing verified cache entry is reused rather than re-downloaded;
- size is checked, and the record's checksum when one is supplied;
- a **retriable** transport failure aborts the task so it retries, instead of
  producing a degraded result;
- a **permanently missing** object is recorded and the record still analyses
  text-only;
- object identity and staging outcome are recorded in provenance without
  credentials.

Staging **never** mutates or deletes the canonical remote object: Allas holds
the canonical copy, the cache is a local performance concern.

Cache pruning is operator-configurable. On Laskin it is **disabled by decision**
(staged objects are retained until cleared manually), so monitor the cache
directory size and clear it deliberately:

```bash
du -sh <private-root>/analysis/ai26/cache/media-staging
```

## Enable cron

Preferred installation is the idempotent helper:

```bash
cd /mnt/workspace/LaclauGPT-Data-Analysis
LACLAUGPT_PRIVATE_ROOT=/mnt/workspace/LaclauGPT-Private/runtime/ai26 \
  bash scripts/install_ai26_laskin_cron.sh
```

The installer re-freezes the run manifest first, installs exactly one tagged
entry, replaces older invocations of the same wrapper, and then runs the wrapper
in `--check` mode using the exact private-root contract that cron will receive.
Installation exits non-zero if freezing or preflight fails.

The resulting canonical entry is:

```cron
*/10 * * * * LACLAUGPT_PRIVATE_ROOT=/mnt/workspace/LaclauGPT-Private LACLAUGPT_MAX_TASKS=10 LACLAUGPT_OBJECT_STORE_REQUIRED=0 LACLAUGPT_LLM_ALLOW_QWENCLOUD=1 /bin/bash /mnt/workspace/LaclauGPT-Data-Analysis/scripts/run_ai26_laskin.sh >> /mnt/workspace/LaclauGPT-Private/runtime/ai26/analysis/ai26-laskin-analysis.log 2>&1 # LaclauGPT AI26 analysis
```

Collection and the stage watchdog run at `*/15`; the analysis tick runs at `*/10`.
`LACLAUGPT_MAX_TASKS` bounds each cycle, and `flock` prevents accidental overlap.

If installing manually, back up the crontab first:

```bash
crontab -l > /mnt/workspace/LaclauGPT-Private/runtime/ai26/analysis/crontab.backup.$(date -u +%Y%m%dT%H%M%SZ).txt
crontab -e
```

Cron is the only scheduler. The worker is bounded, so nothing keeps a perpetual
process or an internal scheduler alive.

## Disable cron

```bash
crontab -l | grep -v 'run_ai26_laskin.sh' | crontab -
```

## Verify cron actually runs

Cron provides a minimal environment, which is the usual cause of a job that
works by hand but not on schedule:

```bash
env -i LACLAUGPT_PRIVATE_ROOT=/mnt/workspace/LaclauGPT-Private/runtime/ai26 \
  /bin/bash /mnt/workspace/LaclauGPT-Data-Analysis/scripts/run_ai26_laskin.sh --once

tail -50 /mnt/workspace/LaclauGPT-Private/runtime/ai26/analysis/ai26-laskin-analysis.log
crontab -l | grep run_ai26_laskin
```

Confirm that an unattended tick creates new results in the effective AI26
analysis collection (for the deployed run this is `ai26__analyzed`) and that a
known failing cycle produces a non-zero exit.

## Status and health

```bash
crontab -l | grep run_ai26_laskin
tail -50 /mnt/workspace/LaclauGPT-Private/runtime/ai26/analysis/ai26-laskin-analysis.log
.venv/bin/laclaugpt-preflight
```

The presence of a lock file alone is not evidence of a live job; `flock`
ownership is authoritative. Repeated exit code `3` means a previous tick
is still running; inspect backlog, `LACLAUGPT_MAX_TASKS`, and the log.

## Recovery after a failed run

1. Read the tail of the log and identify the failing stage.
2. If a hash mismatch is reported after an update, rerun the cron installer. It
   deliberately re-freezes the manifest against the deployed public revision.
   If a config/codebook hash still mismatches, inspect the intended private
   inputs and freeze deliberately rather than editing hashes by hand.
3. If a backend is unreachable, restore it before re-enabling cron; the worker
   fails closed rather than writing partial results.
4. If a task exhausted its attempts it is dead-lettered with its durable failure
   history preserved; requeue through the normal task contract rather than
   editing Redis by hand.

## Safe update / restart

```bash
crontab -l | grep -v 'run_ai26_laskin.sh' | crontab -   # pause
cd /mnt/workspace/LaclauGPT-Data-Analysis
git pull --ff-only origin main
.venv/bin/python -m pip install -e '.[remote,ollama,dev]'
.venv/bin/python -m pytest
.venv/bin/laclaugpt-preflight
# Re-freeze to the newly deployed public revision, reinstall cron, and verify
# the exact cron environment. Do this before the first post-update worker tick.
LACLAUGPT_PRIVATE_ROOT=/mnt/workspace/LaclauGPT-Private/runtime/ai26 \
  bash scripts/install_ai26_laskin_cron.sh
./scripts/run_ai26_laskin.sh --once
```

The install helper now performs the required re-freeze after every code update
and refuses to install cron unless a bounded production-path cycle exits `0`.
The public Git SHA therefore remains a meaningful provenance invariant rather
than a manual trap after each merge.

## Test one synthetic record end to end

Use a synthetic/public-safe record rather than private research material:

1. Publish one synthetic canonical record with a `handoff.status=ready`
   envelope for the run id.
2. Run `./scripts/run_ai26_laskin.sh --debug --once`.
3. Confirm the log shows: record resolved, staging outcome, stage transitions
   with prompt identity, persistence, and a final status.
4. Confirm the durable result in MongoDB carries the run id, model, public Git
   SHA and config/codebook hashes.
5. Re-run and confirm the idempotency key prevents a duplicate scientific
   result.

## Where results and provenance live

- **MongoDB** — durable canonical records, analysis results and failure history.
- **CSC Allas/S3** — large artifacts under the shared project prefix.
- **Redis** — coordination only: task stream, leases, heartbeats. Redis is never
  the canonical schema, and losing Redis must not erase a completed result.
- **Provenance** — every model-assisted stage records prompt id/version/hash,
  rendered-prompt hash, model, configuration revision, codebook revision and
  the public Git SHA. Machine identity stays provenance-only.

## Privacy boundaries

- never commit credentials, connection strings, access keys or cookies;
- keep logs, cache and staged media under the private root;
- do not expose private source lists or row-level research data in any public
  artifact;
- treat prompt/evidence bodies as research data: `LACLAUGPT_TRACE=1` is a
  deliberate opt-in;
- the six formation anchors are provisional sensitising concepts, never actor
  identities or ground truth.


## Canonical runtime contract (#272)

The Laskin worker reads study semantics from the packaged canonical AI26 protocol
created in #269. Operational code must not duplicate the AI26 study boundary or
report dimensions.

The public profile controls:

- `filters.date_after` for incremental Collection -> Analysis ingestion;
- the analysis stage map recorded in runtime provenance;
- the 24h periodic-report interval;
- report grouping dimensions (signifier, formation, author, arena, language,
  region, topic);
- deterministic config and codebook fingerprints.

The Collection handoff query uses a strict `$gt` comparison for
`filters.date_after`, so the documented AI26 rule “after 2026-09-01” is
configuration, not Python logic.

### Visualization handoff

The distributed analysis path writes directly to namespaced MongoDB collections.
No bespoke export step is required for the dashboard:

| Collection role | Payload | Visualization use |
| --- | --- | --- |
| `analysis_results` | canonical analyzed record under `result`, task/run identity and provenance | recent feed, item drilldown, signifier/formation timelines, actors/entities, evidence inspection, DNA/SNA fields when present |
| `analysis_failures` | failed task identity, attempt, error class, provenance, provider finish reason and a diagnostic-only raw response capped at 16,384 characters (with original length + truncation flag) | operational diagnostics only; never research output |
| `periodic_summaries` | stable report id, scope, 24h window, structured summary payload, SHA-256 and protocol provenance | report views, trend summaries, bounded historical context |

The raw failure response is deliberately stored only in the failure collection. It is diagnostic evidence for parser/provider post-mortems, not an analysed artifact, and visualization/public research surfaces must not promote or expose it.

All collections are namespaced through `Settings.distributed_namespace`, and
all report queries are isolated by both `project_id` and `run_id`.

A periodic report document has the stable identity key:

```text
(project_id, run_id, report_id)
```

and contains `scope_key`, `window_start`, `window_end`, the complete
`PeriodicDiscourseSummary` under `payload`, its `sha256`, and canonical
config/codebook revisions. Re-running the Laskin wrapper updates
the same latest completed 24h report rather than creating duplicates.

### Periodic report operation

The normal wrapper runs reports automatically after a successful analysis
cycle. It can also be invoked directly:

```bash
.venv/bin/laclaugpt-phase1-laskin-report --run-id "$LACLAUGPT_RUN_ID"
```

Set `LACLAUGPT_PERIODIC_REPORTS=0` only for deliberate maintenance/debugging.
A report failure makes the wrapper exit `4`, separately from worker/task failures,
so unattended monitoring can distinguish a missing research report from a broken analysis cycle.

### Configuration changes and stale work

The canonical AI26 profile and codebook fingerprints are added to worker and
report provenance. Changing a meaningful public protocol setting therefore
changes the fingerprint recorded with new outputs. The existing frozen private
run-manifest hashes remain responsible for private configuration/codebook
pinning; together these two layers preserve the public/private split without
placing private AI26 material in this repository.

### Historical baseline isolation

These changes are additive to the current pipeline. They do not modify the
historical `phase-0` baseline or its runtime. Public tests use only packaged
public profiles and synthetic values.
