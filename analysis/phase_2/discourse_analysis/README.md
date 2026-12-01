# Phase 2 — Laclauian discourse analysis (#675)

Phase 2 is the core analytical step: it reads phase 1's social-semiotic
description and analyses the same material through Ernesto Laclau and Chantal
Mouffe exclusively, following the Toivio–Palonen consensus that the same
framework applies to all political discourse.

It is deliberately a separate package. It imports no phase-1 code, needs no
video model, and has its own SQLite store. Phase 1 writes the description;
phase 2 interprets it. Phase 3 (DNA/SNA/controversy/RDF) is optional and separately runnable.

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
The detailed [v2 system prompt](system_prompt_v2.md) is the #675 candidate
for isolated evaluation only. It implements the twelve report sections and
fixed source citation keys in one text-model call. The preceding
[v1 draft](system_prompt_v1.md) is retained for reproducibility.
The prompt is not approved for production until researcher review and
authorized sample validation. Earlier checkpoints are not relabelled or
overwritten; use a fresh evaluation database for v2 comparisons. Each new
result stores the resource ID, version, path and SHA-256 of the exact
system instructions. No PDFs or external retrieval are needed at runtime.

## See also

- [METHODOLOGY.md](METHODOLOGY.md) — theoretical boundary and references
- [Phase 3 candidate theories](../../phase_3/extensions/CANDIDATE_THEORY.md) — optional extensions
- [Phase 1 methodology](../../phase_1/social_semiotics/METHODOLOGY.md)

## Command line

```bash
export PHASE2_BASE_URL=http://localhost:11434/v1
python -m analysis.phase_2.discourse_analysis --phase1-db data/phase1/results.sqlite \
  --project ai26 --source https://example.org/post/1 --model YOUR_TEXT_MODEL
```
