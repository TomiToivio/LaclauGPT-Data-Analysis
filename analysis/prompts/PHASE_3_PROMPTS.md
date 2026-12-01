# Phase 3 system prompts

**Phase 3 has no prompts, and no code.** `analysis/phase_3/extensions/` contains two design documents —
`CANDIDATE_THEORY.md` and `CONTROVERSY_MAPPING.md` — and nothing that calls a model. This file records
that absence deliberately, because a prompt document that quietly omitted phase 3 would read as an
oversight rather than a decision.

The issue's own rule: *"Do not implement, refactor or expand them before phases 1 and 2 are robust. No
plugin framework or experimental methods now."*

## What phase 3 is for, and what it may not do

| Candidate module | Theory | Role if it is ever built |
| --- | --- | --- |
| Luhmann | systems theory | a **comparative** reading reported beside a Laclauian one, never blended into it |
| Lacanian layer | enjoyment / *jouissance* | an **affect** module: what attaches a subject to a discourse |
| Controversy mapping | ANT-informed method | map a sociotechnical controversy; a method with an ontology, not a vocabulary |

The reason for the separation is stated in `CANDIDATE_THEORY.md` and is worth repeating here: Laclau and
Mouffe explain meaning as the articulation of demands; Luhmann explains it as the operation of
communication systems. A record that mixed them could not be attributed to either, and an unattributable
record is not a finding.

## What a phase-3 prompt would have to satisfy before it is written

- **Attribution.** Every claim names the theory that licenses it. No shared vocabulary across modules.
- **Separate records.** A phase-3 module writes its own table, keyed to the same source id. It never
  appends fields to a phase-2 record.
- **No gate on phase 2.** Phase 2 must run unchanged whether or not a phase-3 module exists.
- **Sources with pages.** The same standard as phase 2: fixed reference keys, chapter-level, no invented
  page numbers, no claims of having read what was not supplied.
- **A test that the module is optional.** Removing `analysis/phase_3` must leave phases 1 and 2 green.

Until those hold, the honest state is the one in the repository: two documents and no prompt.
