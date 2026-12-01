# Analysis packages (#675)

Three independently runnable packages, built alongside — not on top of — the historical implementation in
`src/laclaugpt_data_analysis/` and `laclaugpt/`, which is left untouched and keeps running.

```text
analysis/
  phase_1/social_semiotics/     implemented: five steps, text/image/video -> analysis + record
  phase_2/discourse_analysis/   implemented: Laclau and Mouffe
  phase_3/extensions/           optional: DNA, SNA, controversy mapping, RDF
```

| Phase | Theory | Status | Gate |
| --- | --- | --- | --- |
| 1 — social semiotics | Kress 2010; van Leeuwen 2005; Moreno Barreneche 2023 | five steps, tested | — |
| 2 — Laclauian discourse analysis | Laclau and Mouffe only | one text-model step | completed Phase 1 output |
| 3 — extensions | Leifeld, White, Venturini & Munk, RDF | four opt-in methods | completed core output |

## Rules for this tree

- **Phases 1 and 2 are the core.** They are a complete run. Phase 3 is optional and may never become a
  prerequisite for either.
- **Phase 2 consumes Phase 1's persisted output, and uses text models
  only — it must run on a machine with no GPU, video or web stack installed.
- **One theory per phase, named in the record.** Phase 2 is Laclau and Mouffe; the Lacanian layer, systems
  theory and the rival discourse-analytic traditions are deferred to Phase 3 so that no record mixes theories
  it cannot attribute.
- **Each package is readable in one sitting.** One analysis step per file, shared plumbing in small named
  modules, no framework.
- **The old implementation is reference material.** Nothing here imports or modifies it; compatibility and
  migration are separate, later decisions.
- **Everything runtime goes below `data/`.** Databases, keyframes, logs and exports are ignored by Git.
- **Secrets stay in the private repository.** Public code reads them through environment variables.

## Where to start

- Phase 1: [phase_1/social_semiotics/README.md](phase_1/social_semiotics/README.md), method and proposed
  prompts in [METHODOLOGY.md](phase_1/social_semiotics/METHODOLOGY.md), page-cited basis in
  [SOURCES.md](phase_1/social_semiotics/SOURCES.md)
- Phase 2: [phase_2/discourse_analysis/METHODOLOGY.md](phase_2/discourse_analysis/METHODOLOGY.md)
- Phase 3: [phase_3/extensions/CANDIDATE_THEORY.md](phase_3/extensions/CANDIDATE_THEORY.md)

## Run independently

From the repository root, use the existing Phase 1 CLI and the new Phase 2 and
Phase 3 CLIs. Each phase has its own model endpoint and checkpoints/output.

```bash
export PHASE1_BASE_URL=http://localhost:8000/v1
export PHASE2_BASE_URL=http://localhost:11434/v1
python -m analysis.phase_1.social_semiotics data/source.json --model YOUR_MODEL
python -m analysis.phase_2.discourse_analysis --phase1-db data/phase1/results.sqlite \
  --project ai26 --source https://example.org/post/1 --model YOUR_TEXT_MODEL
```

Stop here for a complete core run. For optional methods, see
[Phase 3 instructions](phase_3/extensions/README.md).
These are isolated development packages, not a production migration.
