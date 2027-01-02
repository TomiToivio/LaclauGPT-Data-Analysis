> **Publication status:** Phase labels in this document are historical; the former phase roadmap is retired. Current research is not phase-gated. See the umbrella [publication policy](https://github.com/TomiToivio/LaclauGPT/blob/main/AGENTS.md).

# Repository map

Where things live, in one page. Written for a Python developer or a social-science researcher who needs to
locate a pipeline stage, inspect a result or run the worker.

## The one-paragraph version

This repository is the **Data Analysis** stage of LaclauGPT. It consumes documents collected elsewhere
([Data Collection](https://github.com/TomiToivio/LaclauGPT-Data-Collection)), runs the AI26 discourse
analysis (Laclau/Mouffe categories, evidence-anchored), and writes canonical records plus an analysis result
into MongoDB. A separate repository renders them
([Data Visualization](https://github.com/TomiToivio/LaclauGPT-Data-Visualization)). The scientific contract
lives in the meta-repository's `LaclauGPT_Ideological_Contestation_Over_AI.md` and `THEORY.md`; **this repository implements it and
must not quietly reinterpret it.**

## Top level

| path | what it is |
| --- | --- |
| `src/laclaugpt_data_analysis/` | the package — all production code |
| `tests/` | pytest suite; the fastest way to learn behaviour |
| `scripts/` | operator entry points (shell wrappers, cron targets, one-off tools) |
| `config/`, `codebooks/`, `contexts/`, `ontology/`, `schemas/` | data the pipeline reads: study configs, codebooks, context packs, ontology, JSON/RDF schemas |
| `docs/` | operational and acceptance documentation (see "Where to read first" below) |
| `deployment/`, `external/`, `evaluation/`, `tools/` | deployment assets, vendored externals, evaluation harnesses, ad-hoc tools |
| `data/` | local runtime output; **not** a source of truth and not versioned content |
| `AGENTS.md`, `CLAUDE.md`, `CODEX.md`, `HERMES.md`, `CODING_STYLE.md`, `CONTRIBUTING.md` | agent and contributor instructions |

## Inside the package

`src/laclaugpt_data_analysis/` is organised by role, not by paper section:

- **`stages/`** — the current analytical pipeline: prompt construction, proposal parsing, post-processing, evidence and
  verbatim handling. Start here to understand the science.
- **`analysis/`**, **`analysis_context.py`** — assembling what a stage sees (context, codebook, prior state).
- **`llm/`** — provider adapters (`ollama.py`), structured-output parsing (`structured_output.py`), JSON repair,
  routing. All model-touching code lives here.
- **`discourse_network/`**, **`sna/`**, **`multimodal/`** — the opt-in extensions. None of them are default.
- **`pipelines/`** — pipeline wiring and the CLI (`laclaugpt-analysis`), including the vendored EP24 steps.
- **`interoperability/`**, **`canonical.py`**, **`schemas`** consumers — the canonical record contract.
- **`phase1_*.py` modules** — the Laskin runtime: config, worker, periodic report, shadow runs.
- **`preflight.py`**, **`deploy_drift.py`**, **`tick_status`-family telemetry** — the
  configuration checks, deployment drift detection and per-cycle status reporting.
- **[`task_queue/`](../src/laclaugpt_data_analysis/task_queue/)** — formerly `task_queue.py`. Existing Python
  imports use `laclaugpt_data_analysis.task_queue`. Read `models.py` for task identity and resume rules,
  `worker.py` for retries and acknowledgement, and the individual store modules for result persistence.

## Entry points (from `[project.scripts]`)

| command | for |
| --- | --- |
| `laclaugpt-analysis-worker` | the bounded analysis worker (claims tasks, analyses, exits) |
| `laclaugpt-analysis` | the pipeline CLI |
| `laclaugpt-phase1-laskin` | one bounded Laskin cycle |
| `laclaugpt-phase1-laskin-report` | the periodic Phase 1 report |
| `laclaugpt-phase1-config` | configuration inspection |
| `laclaugpt-phase1-shadow` | shadow run against the existing pipeline |
| `laclaugpt-summarize-period` | periodic summary |
| `laclaugpt-preflight` | configuration validation, offline and redacted |
| `laclaugpt-freeze-ai26` | freeze the run manifest |
| `laclaugpt-reprocess`, `laclaugpt-ep24`, `laclaugpt-hungary26-roihu` | historical/other studies — dormant |

## Common commands

```bash
# install for development
pip install -e '.[dev,remote,ollama]'   # extras: analysis, arrow, nlp, topics, phase1-nlp, ollama, rag, rdf, remote, dev, all
python -m pytest -q                     # the whole suite
ruff check .                            # lint

# operational (Laskin)
scripts/run_ai26_laskin.sh --check      # preflight only, claims nothing
scripts/run_ai26_laskin.sh              # one bounded cycle (what cron runs)
```

`--check` is the one an operator should run before trusting anything: it validates configuration, checks the
checkout state and prints a verdict without claiming a task.

The explicitly excluded vendored EP24 source snapshots must not be reformatted or changed in the name
of cleanup; see `pyproject.toml` and `docs/EP24_SOURCE_INVENTORY.json`. Do not assume a successful
unit test run proves AI26/EP24 runtime parity: verify representative fixtures and deployment entry
points when changing the relevant modules.

## Where to read first

1. `docs/AI26_DISTRIBUTED_WORKER.md` — how one cycle is claimed, bounded and finished.
2. `docs/AI26_STEP_BY_STEP.md` — what the stages do, in order.
3. `docs/AI26_PROMPT_BUDGET_425.md` — why the prompt budget is what it is (measured, not guessed).
4. `docs/AI26_LASKIN_ANALYSIS.md` — running it on the Laskin host.
5. `CODING_STYLE.md` — the conventions this repository actually follows.

## Where to look

| Location | Responsibility | Reader's entry point |
| --- | --- | --- |
| `src/laclaugpt_data_analysis/stages/` | **Active analysis pipeline**: one main file per stage, plus runner, evidence and shared helpers | [README step map](../README.md#active-analysis-pipeline--one-main-file-per-step) and [Data Analysis Pipeline](DATA_ANALYSIS_PIPELINE.md) |
| `laclaugpt/step_01_preprocess.py` through `step_07_sna.py` | Tomi's human-owned readable scaffold and compatibility surface; some steps still raise `NotImplementedError` and this is not the active runtime | [Human pipeline](../laclaugpt/HUMAN_PIPELINE.md) |
| `laclaugpt/pipeline_runner.py` | Human-scaffold orchestration, separate from the active `stages/runner.py` | [Human pipeline](../laclaugpt/HUMAN_PIPELINE.md) |
| `laclaugpt/pipeline_*.py`, `laclaugpt/laclaugpt_*.py` | Supporting I/O, storage, models, prompts, provider helpers | [Coding style](../CODING_STYLE.md) |
| `src/laclaugpt_data_analysis/` | Installable Python package, shared contracts, operational integrations | [Data Analysis Pipeline](DATA_ANALYSIS_PIPELINE.md) |
| `src/laclaugpt_data_analysis/analysis/` | Optional and complementary analytical backends | [Methods](methods/) |
| `src/laclaugpt_data_analysis/llm/` | Model interfaces, routing and output handling | [Prompt library](PROMPT_LIBRARY.md) |
| `src/laclaugpt_data_analysis/pipelines/` | Versioned operational pipeline implementations, including legacy adapters | [Data Analysis Pipeline](DATA_ANALYSIS_PIPELINE.md) |
| `config/` | Project, machine and execution configuration | [AI26 Laskin operations](AI26_LASKIN_OPERATIONS.md) |
| `codebooks/`, `contexts/` | Research coding instruments and context | [Codebooks](../codebooks/README.md) |
| `scripts/`, `deployment/` | Entry-point scripts, batch/cron and deployment wrappers | [Analysis runtime](ANALYSIS_RUNTIME.md) |
| `tests/` | Unit, integration and regression tests | `pyproject.toml` pytest configuration |
| `docs/` | Contracts, operations and methodology documentation | [Data Analysis Pipeline](DATA_ANALYSIS_PIPELINE.md) |

## Current layout and safe migration policy

The repository deliberately has **separate surfaces**, not interchangeable copies
of the same research code:

1. `src/laclaugpt_data_analysis/stages/` is the active analysis pipeline. Its
   `runner.py` sequences preprocess, visual/frame, summary, Laclau, postprocess and graph; each stage
   has its own main file and the README map links them directly.
2. The `laclaugpt/` directory is Tomi's human-owned readable scaffold and a
   compatibility surface. Its seven `step_*.py` files are **TOMI-LOCKED** and
   some still raise `NotImplementedError`; do not edit, rename, move or replace
   them without explicit step-specific authorization. They are not the active
   runtime and must not be described as such.
3. The rest of `src/laclaugpt_data_analysis/` provides shared contracts, runtime,
   storage, LLM and operational infrastructure.

Some legacy study and EP24 artifacts are intentionally present. Do not delete
them merely because their names look old. First establish callers, contracts
and provenance requirements, then migrate incrementally with regression tests.
For the ongoing pipeline-readability work, coordinate with
[issue #303](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/303).
For the repository-wide cleanup, see
[issue #523](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/523).

## Python documentation conventions

- Use PEP 8 naming and consistently formatted imports.
- Use concise PEP 257 module and public-function/class docstrings with a
  description of inputs, outputs and exceptional behavior where useful.
- Explain **why** a methodological branch, compatibility adaptation, privacy
  rule or provenance guard exists. Do not narrate obvious Python syntax.
- Prefer explicit, readable functions over extra layers of generic wrappers.
- Keep theory/prompt edits separate from readability-only changes: wording
  changes can alter model outputs.

**Practical test:** A reader should find the scientific step in a numbered
file, its supporting contract or adapter in a descriptively named module,
and the operational invocation in one documented CLI or script.

## Rules a newcomer will otherwise learn the hard way

- **The paper is upstream of the code.** Existing methodological contracts remain protected; a change that alters what a code
  *means* is a scientific decision, not a refactor.
- **Nothing writes unless it is configured to.** The object store, the review log and other side effects are
  opt-in by environment variable, and a missing variable must disable the write, never silently enable it.
- **Telemetry must not fail a cycle.** Journal, progress and status writers are best-effort by design.
- **`data/` and checkouts are runtime state.** Merged fixes do not take effect until the checkout is
  refreshed — verify the running behaviour, not the git state.
