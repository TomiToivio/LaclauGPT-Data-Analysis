# Phase 2 — Laclauian discourse analysis (#675)

Phase 2 is the core analytical step: it reads phase 1's social-semiotic
description and analyses the same material through Ernesto Laclau and Chantal
Mouffe, with Emilia Palonen's formula of populism as analytical vocabulary.

It is deliberately a separate package. It imports no phase-1 code, needs no
video model, and has its own SQLite store. Phase 1 writes the description;
phase 2 interprets it. Phase 3 (DNA/SNA/RDF) is optional and not implemented.

## The step

`step_1_discourse_analysis.py` asks a text model to examine:

- demands, claims, values and identities;
- nodal, floating and empty signifiers, with evidence;
- chains of equivalence and difference;
- frontiers, antagonisms and collective subject positions;
- affects, leadership claims and hegemonic projects;
- absences, ambiguities and limitations.

The framework is applied to **all political material**, not only to material
already classified as populist. There is no populist/non-populist gate, no
ideology label and no populism score. The prompt explicitly forbids DNA, SNA,
RDF, sentiment scores and external ideology taxonomies.

## Handoff from phase 1

Phase 2 accepts a `Phase1Handoff`:

```python
from discourse_analysis import DiscourseStore, Phase1Handoff, run_phase_2

item = Phase1Handoff(
    source_id="https://example.org/item/1",
    project_id="ai26",
    social_semiotics="Phase 1 description …",
    text="original source text …",
    modes_available=["text"],
)


def analyze(prompt: str, evidence: str) -> str: ...  # a text model, injected


store = DiscourseStore("phase2.sqlite3")
result = run_phase_2(item, store, analyze=analyze)
print(result.output["analysis"])
```

The handoff is intentionally plain: it carries the phase-1 description and
source text, not a live database connection. A caller can read those fields
from phase 1's SQLite store, a JSON export, or an authorized cross-host
transfer without importing phase 1's runtime.

## Resumability and isolation

The store is keyed by `(project_id, source_id, step)`. A completed step is not
called again; a failed step stays failed and can be retried. The phase-2 store
never writes to phase 1 or legacy collections.

## Status

This is the first phase-2 increment on the development branch. It is not wired
into production Laskin/Roihu jobs and does not replace the legacy pipeline.
The prompt is a draft until Tomi/Emilia approve the phase-2 methodology; the
phase-1 prompt review decisions do not silently activate it.
