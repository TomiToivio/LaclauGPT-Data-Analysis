# The analysis, in three phases

Read this file first. Everything else is one of the pieces listed here.

```
analysis/
  run.py                        the switchboard: which phases and optional methods run
  phase_1/                      multimodal social semiotics  (required)
  phase_2/                      discourse analysis          (required, reads phase 1)
  phase_3/                      optional methods            (any combination, or none)
  tests/                        tests that run the whole chain with a fake model
```

The rule for everything below: **phase 1 describes, phase 2 interprets, phase 3 derives.** A phase
never re-does another phase's work, and a broken optional method cannot damage the core run.

## Phase 1 — social semiotics (required)

`phase_1/social_semiotics/` turns one source item — a post, an article, an image, a video — into a
description a researcher can read: what it represents, who appears in it, what it says, and how it
makes meaning. Politics and ideology are described carefully and **not** interpreted through theory;
that is phase 2's job.

Five steps, each a file, each independently testable: preprocess → image → video → social semiotics →
postprocess. A missing modality is a `skipped` step with a reason, never an error, so text-only
material works on a machine with no GPU and no video libraries.

The record says which modes the analysis actually had (`modes_available` / `modes_unavailable`), so an
analysis of a silent clip cannot be read as one that heard the speaker.

Read `phase_1/social_semiotics/README.md` and `METHODOLOGY.md` (the three approved books and the
proposed prompt wording).

## Phase 2 — discourse analysis (required)

`phase_2/discourse_analysis/` reads what phase 1 wrote and interprets it through Ernesto Laclau and
Chantal Mouffe, with Emilia Palonen's vocabulary. It imports no phase-1 code, needs no video, and has
its own database: the handoff is a plain record with the phase-1 description and the source text.

One step: `step_1_discourse_analysis.py`. Its prompt asks about demands and claims, nodal, floating
and empty signifiers, chains of equivalence and difference, frontiers and antagonisms, subject
positions, leadership claims and hegemonic projects — for **all** political material, with no
populist/non-populist gate and no ideology label.

Read `phase_2/discourse_analysis/README.md`.

## Phase 3 — optional methods (switch on what you need)

Each method reads the two analyses and writes one artefact. None is required, and a method that is
switched off is not imported at all.

| Method | File | Answers | Output |
|---|---|---|---|
| DNA — discourse network analysis | `phase_3/dna/dna.py` | which signifiers are talked about together | `dna.json` |
| SNA — social network analysis | `phase_3/sna/sna.py` | which actors are mentioned together | `sna.json` |
| Controversy analysis | `phase_3/controversy/controversy.py` | where two declared poles are set against each other | `controversy.json` |
| RDF graph | `phase_3/rdf/rdf.py` | one entity, however many steps mention it | `graph.ttl` |

Two honest limits, stated in the code as well:

- **The vocabulary is declared by the researcher** (`signifiers`, `actors` in the switchboard). The
  code does not guess what counts as a signifier. `quoted_phrases.json` lists phrases the models
  themselves quoted, as candidates to read — not as a taxonomy.
- **An edge is a co-mention, not a relationship.** Two actors in one document may agree, disagree, or
  simply both appear. Controversy analysis narrows this by requiring a contrast marker (`but`,
  `mutta`, `vastakkain`, …) — still a screening step, not a verdict.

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

`items` is a list of dictionaries: `source_id`, `project_id`, `text`, and optionally `image_path` /
`video_path`. `analyze(prompt, content) -> str` is your model — injected, so nothing here knows a
provider, an endpoint or a credential.

From the command line, with a model configured in the environment:

```bash
python analysis/run.py --config                                   # show the switchboard
python analysis/run.py --items items.json --workdir data/analysis  # run it
```

The run writes, under `workdir/`:

```
phase_1.sqlite3        every phase-1 step and its status
phase_2.sqlite3        the discourse analysis per source
phase_3/dna.json       only for methods that were switched on
phase_3/graph.ttl
```

Runs are resumable: a phase-1 or phase-2 step already recorded as `done` is not called again, so a
failed run costs only the work that failed.

## What is deliberately absent

No plugin framework, no registry, no orchestration library, no codebooks, no RAG, no entity
canonicalisation beyond the one IRI rule in the RDF method. Each of those would add a way for a
result to depend on something other than the source and the declared vocabulary.

## Status

Phase 1 and phase 2 are implemented and tested on `development`. Phase 3's four methods are
implemented and tested; DNA and RDF are on in the default switchboard, SNA and controversy are off.

Prompts: phase 1's approved wording in `METHODOLOGY.md` is **not active** — it awaits Tomi's review.
Phase 2's prompt is a draft for the same reason. Results produced with older prompts must not be
presented as results of the revised methodology.
