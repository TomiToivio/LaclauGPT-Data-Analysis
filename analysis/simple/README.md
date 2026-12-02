# The simple pipeline

Three phases, eight small files, no framework. This is the version to read when you
want to know what the pipeline actually does, and the version to edit when you want it
to do something else.

The heavier implementations next door (`analysis/phase_1`, `analysis/phase_2`) remain
the tested reference with storage, media handling and endpoint adapters. This package
does the same intellectual work in the smallest shape that is still honest.

## Files

```text
llm.py                      one function: send two strings, get one string back
phase1_social_semiotics.py  what a source does with meaning        (Kress, van Leeuwen)
phase2_discourse.py         the Laclauian reading of that          (Laclau and Mouffe only)
phase3_dna.py               actor-concept statements + agreement/conflict networks (Leifeld)
phase3_sna.py               identities and typed ties              (White)
phase3_controversy.py       issues, actors, positions, storyline   (Venturini and Munk)
phase3_rdf.py               one graph linking entities across phases
run.py                      the command line
```

Every phase is one prompt plus one `analyse(...)` function that returns a plain dict.
The counting is separated from the model: `phase3_dna.congruence` and `phase3_sna.degrees`
are ordinary functions you can test and change without a model at all.

## Run it

```bash
export LLM_BASE_URL="https://your-endpoint/v1"
export LLM_API_KEY="..."
export LLM_MODEL="qwen3.8-flash"

python -m analysis.simple.run --input records.json --out out/
python -m analysis.simple.run --input records.json --out out/ --phases dna,sna,controversy,rdf
```

Input is a JSON list. Only `id` and `text` are required:

```json
[{"id": "s1", "title": "Minister defends AI plan", "text": "...", "image_url": "...", "video_url": "..."}]
```

Output is plain JSON, one file per thing:

```text
out/phase1.json    what each source does with meaning
out/phase2.json    the discourse reading of each source
out/phase3.json    whichever optional methods you switched on
out/graph.nt       the RDF graph, one triple per line
```

Phase 3 is off unless you name it. `dna` and `sna` work source by source; `controversy`
looks at all the sources at once, so it needs `--boundary` to say what the debate is;
`rdf` needs at least one other phase to have something to link.

## What each phase does

**Phase 1** describes modes, participants, setting, salience, framing, modality, and
what the image or video carries that the words do not. It does not judge. The prompt
forbids deciding whether something is populism or naming a political position.

**Phase 2** reads that description with Laclau and Mouffe's vocabulary: demands, nodal
points, chains of equivalence, logic of difference, frontier, empty signifiers, the
excluded field, what is sedimented. Two rules are in the prompt: use no other theory,
and abstain rather than invent a chain the material does not support. Every political
item is analysed this way — there is no populism detector.

**Phase 3 / DNA** extracts `actor → concept → stance` statements and counts two
networks: congruence (same stance on the same concept) and conflict (opposite stances).
Abstentions are counted but never placed in either network, and repeating a statement
does not strengthen a tie — the method counts what is said, not how often.

**Phase 3 / SNA** extracts identities (sources of action, not only persons) and ties
(relations with a verb and a quotation, typed by domain). A co-mention is not a tie;
the prompt says so and the record keeps `unconnected` separate. The tie criterion you
pass on the command line is stored in the output, because the criterion makes the
network.

**Phase 3 / controversy** maps one bounded debate: issues in the actors' own wording,
actors weighted by the difference they make (with the basis for the weight), positions
with evidence, a short storyline, what was left unmapped, and the position the map
itself takes. The boundary is declared by you, not discovered by the model.

**Phase 3 / RDF** collects every named thing from every phase and emits one graph.
Labels are normalised (lowercase, articles dropped, punctuation removed) and the same
label seen by two phases gets a `skos:closeMatch` line between them. That is a hint to
check, not a claim that two things are the same — hence `closeMatch` and not `sameAs`.

## Editing it

- **Change what a phase asks for**: edit the `PROMPT` string at the top of that file.
  Nothing else refers to its wording.
- **Change how the maths works**: edit `congruence`, `conflict`, `degrees`, `triples`.
  They take dicts and return dicts; no model involved.
- **Add a phase-3 method**: new file with `PROMPT` and `analyse(...)`, then add its name
  to `OPTIONAL` in `run.py` and one `if` block. That is the whole extension point.
- **Use a different model per phase**: pass `ask=...` — every `analyse` accepts it, which
  is also how the tests run without a network.

## Tests

```bash
pytest analysis/simple/tests
```

Fourteen tests, no network: a fake `ask` returns canned replies. They cover the two
theory boundaries (no populism verdict in phase 1, no rival theory in phase 2), the DNA
arithmetic including the frequency guard, the SNA co-mention guard, the controversy
boundary, and the RDF cross-phase link.

## What this is not

No database, no resume, no retries, no cost accounting, no media download, no
validation of model quality. It runs a list of records through prompts and writes JSON.
Those omissions are the point: they are what makes it possible to read in one sitting.
