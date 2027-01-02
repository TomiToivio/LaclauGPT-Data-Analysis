# Code and Markdown inventory — Data-Analysis (issue #1064)

Measured 2027-01-02 on `origin/main` (`e2572b7`) with `git ls-tree` and an `ast` pass over `src/`
(vendored `pipelines/ep24` excluded). This is the recorded inventory the #1064 acceptance criteria
ask for; it is a snapshot and is updated when an increment lands.

## Files by area

Totals: **1 687 files — 1 203 Python, 331 Markdown**.

| Area | Files | Python | Markdown |
| --- | --- | --- | --- |
| `src/` | 579 | 517 | 56 |
| `tests/` | 441 | 429 | 0 |
| `docs/` | 151 | 0 | 147 |
| `analysis/` (legacy tree) | 127 | 89 | 37 |
| `analytical_strategies/` | 88 | 29 | 27 |
| `multimodality/` | 83 | 43 | 29 |
| `scripts/` | 47 | 16 | – |
| `laclaugpt/` (partially locked legacy steps) | 44 | 38 | 5 |
| `tools/` | 24 | 23 | – |
| other (`config`, `phase2`, `codebooks`, `schemas`, `skills`, `.github`, …) | 103 | – | – |

## Largest functions still to review (`ast`: lines / branches)

| Function | Lines | Branches | Status |
| --- | --- | --- | --- |
| `pipeline.py::analyze_record` | 234 | 12 | split in PR #1068 |
| `hungary26_roihu.py::process_record` | 211 | 24 | open |
| `knowledge_graph/projection.py::project_laclau_record` | 211 | 12 | split in PR #1068 |
| `ep24_roihu/runner.py::process` | 200 | 22 | open |
| `distributed_worker/handler.py::run_once` | 196 | 34 | open |
| `periodic_summary/aggregate.py::_aggregate_records` | 193 | 41 | open |
| `stage3/knot/from_analyses.py::build_knot` | 187 | 53 | open |
| `distributed_worker/seeding.py::seed_ready_tasks` | 183 | 26 | split in #1067 (merged) |
| `knowledge_graph/projection.py::project_sna` | 181 | 9 | open |
| `staging/stager.py::stage` | 175 | 20 | open |

## Simplified in this series (readability, behaviour unchanged)

| Module | Before → after | PR |
| --- | --- | --- |
| `ai26_tick_telemetry.py::append_tick` | 226 → 57 lines | #1050 |
| `rdf/materialize.py::materialize_record` | 350 → 45 lines (golden 348 triples) | #1052 |
| `config.py::load_settings` | 125 → 8 lines | #1054 |
| `distributed_worker/seeding.py::seed_ready_tasks` | 239 → 184 lines | #1067 |
| `pipeline.py::analyze_record` | 234 → 138 lines | #1068 (open) |
| `knowledge_graph/projection.py::project_laclau_record` | 212 → 31 lines | #1068 (open) |

## Markdown triage

**331 Markdown files**: `docs/` 147, `src/` 56, `analysis/` 37, `multimodality/` 29,
`analytical_strategies/` 27, `skills/` 6, `laclaugpt/` 5, `codebooks/` 4, `contexts/` 4,
`.github/` 2, root and others 12.

- **Entry points (maintained):** `README.md` (step map + *Trace one statement offline*),
  `AGENTS.md` (owner directives + the #1001 standard), `CODING_STYLE.md`,
  `docs/ACTIVE_PIPELINE_WALKTHROUGH.md`, `examples/synthetic_walkthrough/README.md`.
- **`docs/` root:** 128 files, of which 43 are `AI26_*`, 4 `EP24_*`, 6 `STAGE_*`-family pages;
  `docs/` subfolders hold 10 `proposals`, 4 `methods`, 4 `legacy_ep24_prompts`, `design`,
  `references`, `stage0`.
- **Review status:** the per-file keep / revise / combine / retire decisions are **not yet
  recorded**. Candidates to examine first: `docs/AI26_*.md` (43 pages, likely overlapping
  runbooks and acceptance notes), `docs/proposals/` (10), and the legacy `analysis/` Markdown
  (37 — archival, respect unless clearly obsolete). Third-party and archival material is not
  edited.

## Gaps

- The `docs/` triage table above (next step).
- Larger functions still open: `hungary26_roihu.process_record`, `ep24_roihu/runner.process`,
  `handler.run_once`, `aggregate._aggregate_records`, `build_knot`, `project_sna`, `stager.stage`.
