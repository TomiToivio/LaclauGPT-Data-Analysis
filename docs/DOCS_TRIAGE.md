# Markdown triage — Data-Analysis (issue #1064)

Snapshot 2027-01-02 on `origin/main` (`e2572b7`). The repository holds 331 Markdown files;
`docs/` holds 147, of them 128 at the root and 19 in subfolders. This page records the triage
state the #1064 acceptance criteria ask for. It is a **proposal, not applied edits**: no
existing document was rewritten.

## docs/ root — 128 files by family

| Family / prefix | Files | What it is | Proposed action |
| --- | --- | --- | --- |
| `AI26_*` | 43 | study run history: operational notes, acceptance notes, port records | read and group; move issue- or date-specific pages to an archive folder and merge overlapping runbook prose; **not applied** |
| `other` (topic pages) | 51 | architecture, contract, method and vocabulary pages (e.g. `ARCHITECTURE.md`, `CANONICAL_RECORD.md`, `CODING_STYLE.md`, `DATA_ANALYSIS_PIPELINE.md`, `ACTIVE_PIPELINE_WALKTHROUGH.md`, `RESEARCHER_WALKTHROUGH.md`, `ONTOLOGY_VIEW.md`) | the reference layer; keep, fix links only |
| `LEGACY_*` | 4 | legacy discourse parity, harvest, NLP integration, phase-1 audit | archival: keep as history, no rewrite |
| `CORE_*` | 3 | core boundary audit, prompts/ontology, stages ontology review | keep; consolidate with `ONTOLOGY_*` if overlap is confirmed |
| `EP24_*` | 3 | EP24 comparison, Roihu, legacy prompts | archival: keep |
| `MULTIMODAL*` | 3 | multimodality guide, phase 1, migration | archival: keep |
| `PHASE0`, `PHASE1` (3), `PHASE2` | 5 | phase-era notes (historical vocabulary, see AGENTS.md "Phases are retired") | keep as history; do not revive phase framing |
| `STAGE0*` (3), `STAGE1` | 4 | Stage 0 relevance gate and Stage 1 multimodality pages | keep; candidate merge of the three `STAGE0_*` pages |
| `DISCOURSE`, `ONTOLOGY`, `REDIS`, `REPOSITORY`, `RUNTIME` pairs | 10 | two pages per topic | check pairs for overlap; likely merge candidates |
| `HUNGARY26`, `ROIHU_` | 2 | Roihu study operations | keep |

## Maintained entry points (read first)

`README.md` (step map, *Trace one statement offline*), `AGENTS.md` (owner directives and the shared
#421 standard), `CODING_STYLE.md`, `docs/ACTIVE_PIPELINE_WALKTHROUGH.md`,
`docs/RESEARCHER_WALKTHROUGH.md`, `examples/synthetic_walkthrough/README.md`,
`docs/CODE_AND_MARKDOWN_INVENTORY.md`.

## What is not yet done

- Per-file keep / revise / combine / retire decisions for the 128 `docs/` root pages (this page
  gives families, not individual verdicts).
- Link and example-command verification across the full docs set.
- The `docs/` subfolder pages (19 Markdown: `proposals/` 7, `methods/` 4, `legacy_ep24_prompts/` 4,
  `stage0/` 2, `references/` 1, `design/` 1) still need their own review.
- Archival material (EP24, phase-era notes) is out of scope for rewriting by design.
