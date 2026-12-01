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
| `status` | no | `active`, `planned`, or `historical`; only active studies are schedulable |
| `active` | no | legacy boolean, must agree with status if both are supplied |
| `version` | no | positive study definition integer (default 1; legacy `v1` normalizes to 1) |
| `family_id`, `scope` | no | study grouping and scope |
| `*_policy_version`, `question_set_version`, `codebook_version` | no | nonempty policy version pointers |
| `contexts` | no | project/theory context files fed into the prompt |
| `codebook` | no | public codebook plus optional private overlay |
| `questions` | no | the project's own additive question pack (see below) |

## Reading the registry

```python
from laclaugpt_data_analysis.project_registry import (
    active_projects, list_projects, load_project, project_ids, schedulable,
)

load_project("ai26").languages        # ['en', 'fi']
[p.id for p in active_projects()]     # projects the pipeline may analyse today
```

## From a profile to a versioned study definition

A verdict has to cite the policy it was produced under. `ProjectProfile.as_study_definition()` builds the
versioned definition the membership contract uses, reading what the profile declares — `status`,
`version`, `family_id`, `scope`, and the optional `question_set_version`, `codebook_version` and
`context_policy_version`.

One field is never defaulted: **`relevance_policy_version`**. A study that retains everything still has a
relevance policy, and a verdict attached to a version nobody selected looks complete while being
impossible to re-check. The builder refuses, names the field and the file, and the caller either declares
it in the profile or passes it explicitly. Two *different* answers are an error, not a preference.

```python
definition = load_project("ai26").as_study_definition(relevance_policy_version="rel-v1")
definition.schedulable   # True only for status: active
```

No profile pins a relevance policy version today, so the call refuses for all three studies until one is
named — the gap is visible instead of papered over with `v1`.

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

Call `schedulable(project_id)` before starting a live run; it rejects planned and historical studies.
Profiles without status retain the legacy active default unless explicitly flagged inactive.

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

## Opt-in extensions (#653)

AI26 remains active. FI27 is planned and disabled; EP24 is historical and disabled.
`study_extensions.py` provides immutable versioned relevance proposals, context
snapshots, core fingerprints and question answers. `study_shadow.py` calls the
existing provider protocol only with explicit shadow opt-in; its prompts are separate
from the core and its outputs never mutate canonical records. Pending media returns
not_yet_assessed without a model call. Context is date-filtered and never source evidence.
Question answers require a completed registered core stage and evidence IDs.

Synthetic fake-provider tests exercise contracts, not actual screening accuracy.
Reported call timings and character counts are instrumentation, not token or model
performance measurements. No live routing, data backfill or production configuration
has changed. Integration with actual canonical evidence extraction, review persistence,
live shadow measurements and verified EP24 codebook mapping remain subsequent work.
