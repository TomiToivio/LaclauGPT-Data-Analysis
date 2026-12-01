# Phase 2 — Laclauian discourse analysis (#675)

Phase 2 is the core analytical step: it reads phase 1's social-semiotic
description and analyses the same material through the discourse theory of
Ernesto Laclau and Chantal Mouffe — and only that theory. [METHODOLOGY.md](METHODOLOGY.md)
is the governing statement of the boundary, the page-cited vocabulary and the
acceptance criteria; this file is the package's orientation.

It is deliberately a separate package. It imports no phase-1 code, needs no
video model, and has its own SQLite store. Phase 1 writes the description;
phase 2 interprets it. Phase 3 (DNA/SNA/RDF, and the theories kept out of
phase 2) is optional and not implemented.

## The step

`step_1_discourse_analysis.py` asks a text model to examine:

- demands, claims, values and identities;
- nodal, floating and empty signifiers, with evidence;
- chains of equivalence and difference;
- frontiers, antagonisms and collective subject positions;
- leadership claims and hegemonic projects;
- absences, ambiguities and limitations.

## Theory boundary

Laclau and Mouffe only. The prompt names the exact vocabulary it may use —
articulation, discourse, element and moment, field of discursivity, closure,
nodal point, floating signifier, empty signifier, chain of equivalence, logic of
difference, internal frontier, antagonism, hegemony, myth, subject position,
sedimentation and reactivation, democratic and popular demand — and forbids the
Lacanian, Zizekian, systems-theoretical, critical-discourse-analytic and
psychological apparatus, which belongs to phase 3 as separately attributed
layers. A test fails if a rival theory appears in an analytical question.

The framework is applied to **all political material**, not only to material
already classified as populist. There is no populist/non-populist gate, no
ideology label and no populism score. The prompt explicitly forbids DNA, SNA,
RDF, sentiment scores and external ideology taxonomies.

## Handoff from phase 1

Phase 2 accepts a `Phase1Handoff`. To read one directly from the phase-1 SQLite
checkpoint, use `from_phase1`:

```python
from discourse_analysis import DiscourseStore, from_phase1, run_phase_2

item = from_phase1(
    "phase1.sqlite3",
    project_id="ai26",
    source_id="https://example.org/item/1",
)


def analyze(prompt: str, evidence: str) -> str: ...  # a text model, injected


store = DiscourseStore("phase2.sqlite3")
result = run_phase_2(item, store, analyze=analyze)
print(result.output["analysis"])
```

A caller can also build the handoff from an authorized JSON export or a
cross-host transfer:

```python
from discourse_analysis import Phase1Handoff

item = Phase1Handoff(
    source_id="https://example.org/item/1",
    project_id="ai26",
    social_semiotics="Phase 1 description …",
    text="original source text …",
    modes_available=["text"],
)
```

`from_phase1` opens the phase-1 database read-only and imports no phase-1
runtime. If the phase-1 record has no completed `social_semiotics` analysis it
raises `HandoffError`; the caller can record a skip rather than sending an empty
description to a model.

The handoff is intentionally plain: it carries the phase-1 description and
source text, not a live database connection.

## Resumability and isolation

The store is keyed by `(project_id, source_id, step)`. A completed step is not
called again; a failed step stays failed and can be retried. The phase-2 store
never writes to phase 1 or legacy collections.

## Status

This is the first phase-2 increment on the development branch. It is not wired
into production Laskin/Roihu jobs and does not replace the legacy pipeline.
The prompt is a draft until Tomi/Emilia approve the phase-2 methodology; the
phase-1 prompt review decisions do not silently activate it.

## See also

- [METHODOLOGY.md](METHODOLOGY.md) — theory boundary, page-cited references, proposed prompt sequence, acceptance criteria
- [../../phase_3/extensions/CANDIDATE_THEORY.md](../../phase_3/extensions/CANDIDATE_THEORY.md) — where the excluded theories are proposed
- [../../phase_1/social_semiotics/METHODOLOGY.md](../../phase_1/social_semiotics/METHODOLOGY.md) — the method whose output this step reads
