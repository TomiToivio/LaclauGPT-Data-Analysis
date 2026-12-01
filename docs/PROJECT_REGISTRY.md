# Projects: one pipeline, several studies at once

LaclauGPT is a **generic discourse-analysis pipeline**. A *project* is a configuration — what corpus
window, which languages, which relevance rules, which context files, which codebook, which extra
questions — not a fork of the code. AI26 is running today; FI27 and future AI studies are added as
project profiles.

This page documents the registry added for [#140](https://github.com/TomiToivio/LaclauGPT/issues/140).

## What lives where

```
config/projects/
├── ai26.yaml          # the running project
└── <id>.yaml          # one file per project; the filename must equal the declared id
```

A profile is YAML with at least these keys:

| key | required | meaning |
|---|---|---|
| `project` | yes | project id; must equal the filename stem |
| `dataset` | yes | what is being studied: `title`, `languages`, optional `window`, `relevance` mode |
| `analysis` | yes | which analysis capabilities this project switches on |
| `title` | no | human-readable name; falls back to `dataset.title` |
| `active` | no | `false` declares a project that is not run yet; defaults to `true` |
| `contexts` | no | project/theory context files fed into the prompt |
| `codebook` | no | public codebook plus optional private overlay |
| `questions` | no | the project's own additive question pack (see below) |

## Reading the registry

```python
from laclaugpt_data_analysis.project_registry import (
    active_projects, list_projects, load_project, project_ids,
)

load_project("ai26").languages        # ['en', 'fi']
[p.id for p in active_projects()]     # projects the pipeline may analyse today
```

## Fail-closed rules

The registry refuses to guess, because a guessed project means a corpus analysed with the wrong
rubric:

- an **unknown id** raises, and the error lists the known projects;
- a profile whose `project` key **disagrees with its filename** raises — the two would otherwise
  diverge silently;
- a **missing required key** raises with the key named;
- **two files declaring the same id** raise;
- a **non-project YAML** in the directory raises rather than being skipped;
- a **malformed YAML** raises rather than being skipped.

An inactive project appears in `list_projects()` but not in `active_projects()`: declaring a future
study is not the same as running it.

## Adding a project

1. Copy `config/projects/ai26.yaml` to `config/projects/<id>.yaml`.
2. Set `project: <id>` — it must match the filename.
3. Declare `dataset` (languages, optional window, relevance mode) and `analysis`.
4. Add project context under `contexts/projects/<id>_v1.md` and a public-safe codebook.
5. If the project needs its own questions, add `questions.pack: projects/<id>/questions_v1` and the
   prompt file beside the existing prompt families.
6. Run the tests: a malformed profile fails there before it reaches a corpus.

Nothing in the stage code changes. If adding a project requires a new branch inside a stage, the
generic-pipeline claim is false and the design should be fixed instead.

## What this does not do yet

This is the registry only. Still to come, in separate increments:

- per-project relevance verdicts (`yes / no / uncertain / not_assessed`, missing ≠ negative);
- source-context memory — time-valid roles such as "candidate in the 2027 election", resolved at
  the record's timestamp and rendered as context, never as evidence;
- composable prompt bundles (base + project questions + source context + codebook) with one hash in
  provenance;
- a core/project split in result identity, so a record has one shared analysis and thin project
  addenda rather than one full analysis per project;
- a dashboard switch for concurrent projects with explicit denominators.

Until those land, AI26 runs exactly as before: this change adds a loader and its tests, and does not
alter any live analysis behaviour.
