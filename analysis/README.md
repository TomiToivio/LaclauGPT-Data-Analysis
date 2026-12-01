# Analysis packages (#675)

Three independently runnable packages, built alongside — not on top of — the historical implementation in
`src/laclaugpt_data_analysis/` and `laclaugpt/`, which is left untouched and keeps running.

```text
analysis/
  run.py                        the switchboard: which phases and optional methods run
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
  theory and the rival discourse-analytic traditions are deferred to `phase_3/extensions/` so that no record
  mixes theories it cannot attribute.
- **Each package is readable in one sitting.** One analysis step per file, shared plumbing in small named
  modules, no framework.
- **Vocabulary is declared, never guessed.** Phase 3 tracks the signifiers and actors a researcher lists.
- **The old implementation is reference material.** Nothing here imports or modifies it; compatibility and
  migration are separate, later decisions.
- **Everything runtime goes below `data/`.** Databases, keyframes, logs and exports are ignored by Git.
- **Secrets stay in the private repository.** Public code reads them through environment variables.

## Phase 1 — social semiotics (required)

`phase_1/social_semiotics/` turns one source item into a description a researcher can read: what it
represents, who appears in it, what it says, how it makes meaning. Politics and ideology are described
carefully and **not** interpreted through theory — that is phase 2's job.

Five steps, each a file: preprocess → image → video → social semiotics → postprocess. A missing modality is
a `skipped` step with a reason, never an error, so text-only material works without a GPU or video stack.

Start with [phase_1/social_semiotics/README.md](phase_1/social_semiotics/README.md), the method and proposed
prompts in [METHODOLOGY.md](phase_1/social_semiotics/METHODOLOGY.md), page-cited basis in
[SOURCES.md](phase_1/social_semiotics/SOURCES.md).

## Phase 2 — discourse analysis (required)

`phase_2/discourse_analysis/` reads what phase 1 wrote and interprets it through Laclau and Mouffe, with
Emilia Palonen's vocabulary. It imports no phase-1 code, needs no video, and has its own database.

One step: `step_1_discourse_analysis.py`. The prompt asks about demands and claims, nodal, floating and empty
signifiers, chains of equivalence and difference, frontiers and antagonisms, subject positions, leadership
claims and hegemonic projects — for **all** political material, with no populist/non-populist gate.

Read [phase_2/discourse_analysis/METHODOLOGY.md](phase_2/discourse_analysis/METHODOLOGY.md).

## Phase 3 — optional methods (switch on what you need)

Each method reads the two analyses and writes one artefact. None is required, and a method that is switched
off is not imported at all.

| Method | File | Answers | Output |
| --- | --- | --- | --- |
| DNA — discourse network analysis | `phase_3/dna/dna.py` | which signifiers are talked about together | `dna.json` |
| SNA — social network analysis | `phase_3/sna/sna.py` | which actors are mentioned together | `sna.json` |
| Controversy analysis | `phase_3/controversy/controversy.py` | where two declared poles are set against each other | `controversy.json` |
| RDF graph | `phase_3/rdf/rdf.py` | one entity, however many steps mention it | `graph.ttl` |

Two honest limits, stated in the code as well:

- **The vocabulary is declared by the researcher** (`signifiers`, `actors` in the switchboard). The code does
  not guess what counts as a signifier. `quoted_phrases.json` lists phrases the models themselves quoted, as
  candidates to read — not as a taxonomy.
- **An edge is a co-mention, not a relationship.** Two actors in one document may agree, disagree, or simply
  both appear. Controversy analysis narrows this by requiring a contrast marker (`but`, `mutta`, `vastakkain`, …)
  — still a screening step, not a verdict.

Further theory for phase 3 — Luhmann, Lacan, Marchart, controversy mapping — is documented, not implemented, in
[phase_3/extensions/CANDIDATE_THEORY.md](phase_3/extensions/CANDIDATE_THEORY.md) and
[phase_3/extensions/CONTROVERSY_MAPPING.md](phase_3/extensions/CONTROVERSY_MAPPING.md).

## Switching methods on and off

Edit one dictionary in `analysis/run.py`. Nothing else.

```python
CONFIG = {
    "phase_1": True,
    "phase_2": True,
    "phase_3": {"dna": True, "sna": False, "controversy": False, "rdf": True},
    "signifiers": ["tekoäly", "kilpailukyky", "perusoikeudet"],
    "actors": ["Orpo", "Marin"],
}
```

## Running it

```python
from analysis.run import run

summary = run(items, analyze=my_model, workdir=Path("data/analysis"))
```

`items` is a list of dictionaries: `source_id`, `project_id`, `text`, optionally `image_path` / `video_path`.
`analyze(prompt, content) -> str` is your model — injected, so nothing here knows a provider or a credential.

```bash
python analysis/run.py --config                                    # show the switchboard
python analysis/run.py --items items.json --workdir data/analysis  # run it
```

A run writes `phase_1.sqlite3`, `phase_2.sqlite3`, and only the enabled artefacts under `phase_3/`. Runs are
resumable: a step recorded as `done` is not called again, so a failed run costs only the work that failed.

## Status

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
