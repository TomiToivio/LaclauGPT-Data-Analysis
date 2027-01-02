# AI26 analysis on NooPunk

Operator guide for the **scheduled** AI26 analysis batch on **NooPunk** (every 10 minutes).

This is the counterpart to [`AI26_LASKIN_ANALYSIS.md`](AI26_LASKIN_ANALYSIS.md). The
pipeline is the same and the shared backend is the same; what differs is the machine.
Laskin drains the queue unattended from cron every 10 minutes. NooPunk runs the same
10-minute cadence from its user-level systemd timer `noopunk-ai26-analysis.timer`,
on **Qwen Cloud only** — the owner uses the machine as a desktop, so AI26 never runs
on local Ollama here. The batch stays bounded; the GPU is not used for AI26 analysis.

Part of `TomiToivio/LaclauGPT#71`. Private settings, credentials and research data
never live in this repository; the real machine configuration is in the private
repository.

```text
NooPunk
  noopunk-ai26-analysis.timer (every 10 minutes) invokes
  scripts/run_ai26_noopunk_analysis.sh --model qwen
    └─ bounded batch (--max-tasks records, then exits)
          ├─ maps ai26__records into analysis/run.py items   (read only)
          ├─ runs analysis/run.py: phase 1 -> phase 2 -> optional phase 3
          │     provider : Qwen Cloud (qwen3.8-flash), OpenAI-compatible
          └─ writes SQLite stores + phase-3 artefacts under --workdir

  --model local|cloud instead drive the distributed worker (Ollama protocol)
    └─ legacy plumbing test only; that path is not the AI26 provider
```

Laskin's own 10-minute cron continues independently. The AI26 corpus in MongoDB has
two writers of durable results: the Laskin distributed worker, and the scheduled NooPunk
Qwen batch, which promotes its finished phase-2 rows with `tools/export_noopunk_results.py`
(#898). A NooPunk Qwen run reads the corpus and writes its SQLite artefacts under
`--workdir`; the scheduled job exports those rows into `ai26__analysis_results` under
the dedicated run id `ai26-noopunk-qwen-<UTC start>` (for example
`ai26-noopunk-qwen-20270102T114001Z`), so the authorised dashboards show what the cloud
leg concluded.

**Promotion (#898):** `tools/export_noopunk_results.py` promotes finished phase-2 rows
into `ai26__analysis_results`. It writes the same document shape and one-current-row /
supersede semantics as the distributed writer (`task_queue/mongo_store.py`), is dry-run
by default unless `--apply` is passed, and is aimed at NooPunk batches only. The
scheduled NooPunk job runs it after the batch; an operator can also run it by hand for
an older workdir. It is a promotion of finished batches, not a second writer of the
same keys.


Machine identity is execution provenance. It is never part of scientific source
identity, and NooPunk does not create its own database, bucket or codebook.

## Resource policy (the point of this node)

| surface | policy |
| --- | --- |
| browser collection | **always on** — NooPunk's primary duty |
| analysis | **scheduled every 10 minutes** — Qwen Cloud required (`qwen3.8-flash`) through `analysis/run.py`; `noopunk-ai26-analysis.timer`; never local Ollama |
| visualization | off by default, user activated |

There is **no crontab entry** for analysis on this machine: the schedule is the user
systemd timer `noopunk-ai26-analysis.timer` (every 10 minutes), so `config/machines/noopunk.yaml`
keeps `capabilities.cron: false` and there is no `config/execution/noopunk-cron.yaml`.
The timer owns the NooPunk schedule; keep each tick bounded (one Qwen Cloud batch, flock)
and never move AI26 analysis to local Ollama — this is the owner's desktop.

## Canonical lookup order

Before guessing AI26 settings, inspect:

1. `docs/AI26_REFERENCE_CASE.md`
2. `codebooks/public/ai26_v2.yaml` and `codebooks/public/seed_ai_formations.md`
3. `config/projects/ai26.yaml` — study semantics for this run
4. `config/machines/noopunk.yaml` — this machine's capability layer
5. `docs/AI26_DISTRIBUTED_WORKER.md` and `docs/ANALYSIS_RUNTIME.md`
6. private runtime copies under the private root, when authorised

## Layered configuration

The repository composes three independent layers. Keep their responsibilities
separate — do not put study semantics in a machine file or scheduling in a project
file.

| Layer | Public template | Owns |
|---|---|---|
| project | `config/projects/ai26.yaml` | study semantics, codebook/context/prompt selection, stages |
| machine | `config/machines/noopunk.yaml` | what this machine can do: GPU, local inference, browser capture, backend roles |
| execution | *(none on NooPunk)* | NooPunk's schedule is the user systemd timer `noopunk-ai26-analysis.timer` (no crontab); Laskin owns `config/execution/laskin-cron.yaml` |

`config/machines/noopunk.yaml` differs from Laskin's in exactly the ways the role
requires: `machine_class: laptop`, `browser_capture: true`, `cron: false` (no crontab;
its timer owns the schedule), a smaller default batch, a bounded media-staging cache,
and the Qwen Cloud model (`qwen3.8-flash`).

## Provider: **Qwen Cloud** (required, Tomi 2026-12-08)

AI26 analysis on NooPunk runs on **Qwen Cloud**, the OpenAI-compatible DashScope
endpoint. This is required, not a default that a later agent may quietly trade for a
local model:

| Setting | Environment |
|---|---|
| endpoint | `LACLAUGPT_QWENCLOUD_BASE_URL` (fallback `DASHSCOPE_BASE_URL`) — `…/compatible-mode/v1` |
| credential | `LACLAUGPT_QWENCLOUD_API_KEY` (fallback `DASHSCOPE_API_KEY`) |
| model | `qwen3.8-flash` (`LACLAUGPT_QWENCLOUD_MODEL` / `DASHSCOPE_MODEL`) |

`analysis/run.py` reads that environment (its adapter is
`analysis/phase_1/social_semiotics/inference.py`) and is the entry point that produces
AI26 analysis output on this node. The wrapper runs it for you:

```bash
scripts/run_ai26_noopunk_analysis.sh --model qwen --max-tasks 1
```

That command resolves one credential **pair**, exports it under every name the adapter
consults (`LACLAUGPT_LLM_BASE_URL` / `LACLAUGPT_VIDEO_BASE_URL`,
`LACLAUGPT_LLM_API_KEY` / `LACLAUGPT_VIDEO_API_KEY`, and the `LLM_*` spelling), then
runs `analysis/run.py` on a bounded items file.

**The base URL and the key are a matched pair.** Two pairs exist on this host and they
are not interchangeable: the `ap-southeast-1` base URL with a stale `DASHSCOPE_API_KEY`
answers `HTTP 401 Unauthorized` on every item, while the same request with the live
`LACLAUGPT_QWENCLOUD_API_KEY` succeeds. The wrapper prefers the complete
`LACLAUGPT_QWENCLOUD_*` pair, then the complete `DASHSCOPE_*` pair, and warns when the
two halves come from different families.

**What this path persists, and what it does not.** `analysis/run.py` writes its phase-1
and phase-2 SQLite stores and the phase-3 artefacts under `--workdir` (default
`data/analysis/noopunk-<UTC timestamp>`, gitignored). It does **not** write to MongoDB:
the corpus is read only, and `ai26__records` / `ai26__analysis_results` are unchanged by
a Qwen run. Durable corpus results stay the distributed worker's job.

The `--model local|cloud` modes documented below drive the **distributed worker** and are
legacy Ollama plumbing tests. They do not satisfy the provider contract, and a run of
them is not evidence that NooPunk analysis works.

### Completion budget on this provider (measured, #806)

`qwen3.8-flash` is a thinking model: its reasoning tokens count against `max_tokens`, so the adapter's
4 096-token default is not enough for the long structured calls in this pipeline. Measured on real AI26
canary items against the Qwen Cloud endpoint on 2026-12-08:

| Call | Prompt | Evidence | Result at `max_tokens=4096` | Result at `16384` |
|---|---|---|---|---|
| phase 1, item summary | 727 c | 3 018 c | ok | ok |
| **phase 2, discourse analysis** | **15 688 c** | **16 952 c** | **`ValueError: Model response truncated at max_tokens=4096 (finish_reason=length)`** | **ok** |

The failure is raised in the adapter, not in the discourse step:
`analysis/phase_1/social_semiotics/inference.py` (`analyze_endpoint`, the `finish_reason == "length"`
branch). It is **not** a blank-field/schema failure in
`analysis/phase_2/discourse_analysis/models.py`, which is where the first report of this defect guessed
it was.

A NooPunk run on Qwen Cloud therefore sets the documented knob before running the pipeline:

```bash
export LACLAUGPT_PHASE1_MAX_TOKENS=16384     # reasoning tokens count against this budget
python analysis/run.py --items items.json --workdir <isolated workdir>
```

It applies to every call in the pipeline (the variable is read once by the adapter), so a run that
leaves it at the default will fail on the discourse call of every item, not occasionally. If a later
provider raises the budget need, raise this value deliberately and record the new number here.

*2027-01-02:* the adapter default itself was raised from 4 096 to **8 192**. On the two
provider-comparison probe items (same `analysis/run.py --phases phase_1,phase_2` path, Laskin)
gemma4:12b's phase-2 output stopped at `finish_reason=length` on both items at 4 096 and finished
unchanged at 8 192; Qwen Cloud `qwen3.8-flash` and Ollama Cloud `gemma4:31b-cloud` fit under 4 096
on those items. A Qwen Cloud run still exports 16 384 as above, and `LACLAUGPT_PHASE1_MAX_TOKENS`
still wins over the default.

## Model selection

Model selection is configuration, and it is explicit on both nodes.

| Mode | Model | When |
|---|---|---|
| **local** (default) | `gemma4:e2b` | legacy Ollama plumbing test only — **not** the AI26 analysis provider |
| **cloud** | `gemma4:31b-cloud` | legacy Ollama plumbing test only — **not** the AI26 analysis provider |

```bash
scripts/run_ai26_noopunk_analysis.sh --model local    # default
scripts/run_ai26_noopunk_analysis.sh --model cloud    # explicit opt-in
```

Three properties are enforced rather than documented-and-hoped:

- **cloud is never implicit.** There is no default that reaches the cloud model; the
  `--model` argument decides, and an unrecognised value is rejected instead of
  falling back.
- **`LLM_ALLOW_CLOUD_FALLBACK=0` on both paths.** A *local* run that silently
  escalated to the cloud model would be a rules fork and an unasked cost.
- **the selected model is printed and logged before any work is claimed**, so a run's
  provenance shows which provider actually ran.

## Running a batch

```bash
cd /path/to/LaclauGPT-Data-Analysis
export LACLAUGPT_ENV_FILE=/path/to/private/ai26/noopunk.env

scripts/run_ai26_noopunk_analysis.sh --model qwen --dry-run        # resolve the pair, claim nothing
scripts/run_ai26_noopunk_analysis.sh --model qwen --max-tasks 1    # one record, end to end
scripts/run_ai26_noopunk_analysis.sh --model qwen --max-tasks 3    # the default bounded batch
scripts/run_ai26_noopunk_analysis.sh --model qwen --items own.json --workdir data/analysis/mine
scripts/run_ai26_noopunk_analysis.sh --model cloud --max-tasks 1   # legacy Ollama plumbing test
```

For `--model qwen`, `--max-tasks` is the number of records mapped from `ai26__records`
into the items file (deduplicated, text-only, 400–20 000 characters). Omit `--items` and
the wrapper builds `$workdir/items.json`; pass `--items` when you have your own list.
`--workdir` defaults to `data/analysis/noopunk-<UTC timestamp>`.

The default batch is **3**, deliberately smaller than Laskin's 10: a testing session
should not spend a long paid run, and on the legacy worker path it should not drain work
the always-on node would otherwise have processed. `--max-tasks` raises it when you mean to.

An OS-level lock (`flock`) prevents overlapping interactive runs, so double-invoking
the script exits cleanly rather than double-claiming.

### Required environment

The same required surface as Laskin — the shared distributed backend, not a local
substitute:

| Variable | Why it is required |
|---|---|
| `LACLAUGPT_RUN_ID` | one run identity per run, supplied per invocation |
| `LACLAUGPT_MONGODB_URI` | remote MongoDB; the shared corpus |
| `LACLAUGPT_REDIS_URL` | the shared task plane |
| `LACLAUGPT_S3_BUCKET` | CSC Allas / S3 object plane |
| `LACLAUGPT_LLM_ENDPOINT` | the local inference endpoint |

If any is missing the wrapper fails closed and claims nothing. There is no
local-only fallback on purpose: a workstation that quietly wrote to a local store
would fork the corpus while appearing to work.

For `--model qwen` the required pair is `LACLAUGPT_QWENCLOUD_BASE_URL` +
`LACLAUGPT_QWENCLOUD_API_KEY` (the `DASHSCOPE_*` names work only as a complete pair).
`LACLAUGPT_LLM_MODEL` is not used on this path; the model comes from
`LACLAUGPT_QWENCLOUD_MODEL` and defaults to `qwen3.8-flash`.

## Stopping

Both paths are **bounded** and exit on their own: the worker claims at most
`--max-tasks`, and the Qwen path runs at most `--max-tasks` items under a wall-clock
`timeout`. There is no daemon to stop. To interrupt a long batch, send `SIGINT`/`SIGTERM`
to the process; on the worker path a claimed-but-unfinished task is reclaimed by lease
expiry (`reclaim_idle_ms`), so an interrupted run does not strand work.

## Verifying a run

For a **Qwen run**, everything lands under `--workdir`:

1. `phase_1.sqlite3` — one row per step per source; `social_semiotics` and `postprocess`
   must be `done`, and `multimodal_analysis` / `video_analysis` are `skipped` for a
   text-only item;
2. `phase_2.sqlite3` — `discourse_analysis` must be `done`;
3. `phase_3/` — `dna.json`, `graph.ttl`, and `quoted_phrases.json` when the models
   quoted signifiers. With `signifiers: []` in `analysis/run.py`'s `CONFIG`, the graph
   is empty by design — an empty vocabulary produces an empty graph, not a guess;
4. the console line `AI26 Qwen Cloud analysis: model=qwen3.8-flash pair=…` before the
   run, and `status=0` after it.

The run does not add documents to MongoDB, so a Mongo check is not how a Qwen run is
verified.

**Promoting a finished batch to the ledger (#898):** when the run's phase-2 rows are
`done` and you want the dashboards to see them, export them explicitly (dry-run first):

```bash
python tools/export_noopunk_results.py \
  --workdir "$WORKDIR" \
  --run-id "ai26-noopunk-qwen-$(date -u +%Y%m%dT%H%M%SZ)" \
  # repeat with --apply to write
```

The exporter validates the store exists, maps every finished `discourse_analysis` row,
and will not create a second current row for the same `source_url` in the same run id
(unchanged content is skipped; changed content supersedes, keeping history).

For a **worker run** (`--model local|cloud`, legacy plumbing), confirm on the shared
store instead:

1. the run's records carry `machine`/`execution` provenance showing the interactive
   workstation, not Laskin;
2. exactly one durable result exists per `idempotency_key` — re-running the same item
   must not double-write, and a duplicate concurrent claim is harmless by construction;
3. the model recorded in the result matches the mode you asked for (`gemma4:e2b` for
   local, `gemma4:31b-cloud` for cloud);
4. the item is visible on either node's dashboard, having arrived from the same store.

Existence of a process is not evidence of a completed batch; a healthy run shows a
*recent* result with provenance attached.

## What this runbook deliberately does not contain

No hostname, port, URI, bucket name, account, credential or private filesystem path.
Those live in `LaclauGPT-Private`. This file is the public procedure; the private
repository is the deployment.

## Related

- [`AI26_LASKIN_ANALYSIS.md`](AI26_LASKIN_ANALYSIS.md) — the always-on node
- [`AI26_DISTRIBUTED_WORKER.md`](AI26_DISTRIBUTED_WORKER.md) — worker contract
- [`DISTRIBUTED_PROJECT_STORAGE.md`](DISTRIBUTED_PROJECT_STORAGE.md) — the namespace contract
- `TomiToivio/LaclauGPT` → `docs/AI26_EXECUTION_ARCHITECTURE.md` — the two-machine contract
