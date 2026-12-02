# LaclauGPT analysis: three independent phases (#675)

**Phase 1 + Phase 2 = core LaclauGPT. Phase 3 is entirely optional.**

| Directory | Purpose |
| --- | --- |
| [phase_1/social_semiotics](phase_1/social_semiotics/README.md) | Five steps: preprocess, image/keyframe, video, integrated social semiotics, postprocess |
| [phase_2/discourse_analysis](phase_2/discourse_analysis/README.md) | One text-model call: Laclau and Mouffe, applied to all political discourse |
| [phase_3/extensions](phase_3/extensions/README.md) | Independently enabled DNA, SNA, controversy analysis and RDF |

These packages run alongside the legacy pipeline; nothing here activates them in
production. Use a feature branch targeting development. Keep runtime files in
ignored `data/`, and use separate databases for the phases.

## Run one item

From the repository root with Python 3.11+ and Pydantic 2 installed:

```bash
export PHASE1_BASE_URL=http://localhost:8000/v1
python -m analysis.phase_1.social_semiotics data/source.json --model YOUR_MODEL

export PHASE2_BASE_URL=http://localhost:11434/v1
python -m analysis.phase_2.discourse_analysis \
  --phase1-db data/phase1/results.sqlite --project ai26 \
  --source https://example.org/item/1 --model YOUR_TEXT_MODEL
```

Source JSON: `{"project_id":"ai26","source_id":"https://example.org/item/1","text":"Example source text"}`.
Use the Phase 1 README for image/video settings. Phase 2 reads the saved Phase 1
database, not its Python package or video runtime. Copy the closed SQLite file
to another machine if needed.

Stop here for a complete core run. Optional methods require a separate command:

```bash
export PHASE3_BASE_URL=http://localhost:11434/v1
python -m analysis.phase_3.extensions \
  --phase1-db data/phase1/results.sqlite --phase2-db data/phase2/results.sqlite \
  --project ai26 --model YOUR_TEXT_MODEL --dna --sna --controversy --rdf
```

Remove any flag to disable its method; no flags means no inference or writes.
Nothing automatically uploads data, changes production or combines projects.
For each rerun, use a fresh output directory when comparing methods or models.

## Alternative: the researcher-declared vocabulary switchboard (#711)

`analysis/run.py` also provides a single configuration dictionary for the
three phases. Its separate Phase 3 modules under `analysis/phase_3/` perform
deterministic co-mention screening using researcher-declared signifiers and
actors, rather than the evidence extraction methods under `extensions/`.

```bash
python analysis/run.py --config
python analysis/run.py --items items.json --workdir data/analysis
```

Edit `CONFIG` in that file to turn its methods on and off and declare the
vocabulary. Co-mentions are not social ties or agreement; contrast markers
are not proof of controversy. Its graph is a vocabulary graph. For
actor–concept–stance coding, evidenced directed ties, mapped claims and
cross-step entity candidates, use the separate evidence-based extension CLI
above. Keep the two outputs distinct. Neither path changes legacy production.
