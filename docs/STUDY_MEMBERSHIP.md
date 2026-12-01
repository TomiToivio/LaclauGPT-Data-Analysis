# Study membership: four states, per study, never inferred (#653)

A record's membership of a research project is a **judgement with evidence behind it**, not a property
that follows from keywords, arena, party, or another project's verdict. `study_membership.py` defines
that judgement. It is pure logic — no model calls, no database writes, nothing scheduled.

## Why four states

| state | meaning |
|---|---|
| `yes` | substantive relevance under this study's own policy |
| `no` | assessed and rejected |
| `uncertain` | assessed, genuinely ambiguous; a reviewer must decide |
| `not_assessed` | nobody has looked, or there is no usable text yet (media-only record) |

The two obvious states are not enough. **Missing is not negative:** `not_assessed` is the default for
legacy records, and a failed classification is never turned into `no` — that is how a corpus quietly
shrinks along whatever happened to be flaky. A media-only item with a sparse caption is
`not_assessed` with a deferral note, not excluded.

## Rules the module enforces

- **Per study, per policy version.** A verdict for AI26 says nothing about FI27; a verdict under
  policy `rel-v1` is refused against a study expecting `rel-v2` — re-assess, do not reuse.
- **A final `yes` needs evidence.** A final positive with no evidence id is an assertion, not a
  finding. Provisional verdicts may precede evidence extraction.
- **Human review supersedes, never overwrites.** `add_review()` appends an event; the machine's
  original verdict stays readable, because the disagreement is itself data.
- **Only an active study is scheduled.** `planned` is declared, `historical` is frozen; scheduling
  either raises.

## Study definitions

`StudyDefinition` carries what has to be versioned for reproducibility: `study_id`, `version`,
`status` (`active` / `planned` / `historical`), `relevance_policy_version`, optional `family_id`,
`question_set_version`, `codebook_version`, `context_policy_version`, and a free-text `scope`.

The AI26 definition is active, FI27 is planned, EP24 is historical. Nothing in this module activates
FI27 or changes the running pipeline.

## What is not here yet

- the classifier that produces verdicts (Step 0 stays AI-specific and off by default until a
  shadow evaluation succeeds);
- persistence: verdicts will be stored keyed by `(source_url, study_id, policy_version,
  source_revision)`, which is the next increment;
- context snapshots and versioned question answers, which depend on this verdict contract.

## Reading it

```python
verdict_state([...], source_url, "ai26")   # 'yes' | 'no' | 'uncertain' | 'not_assessed'
members_of([...], "ai26")                  # source URLs whose verdict is yes
ensure_schedulable(study_definition)       # refuses planned/historical
validate_verdict_against_study(verdict, definition)  # refuses wrong study or policy
```
