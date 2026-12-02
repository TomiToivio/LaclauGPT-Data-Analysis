# Phase 3 — optional extensions

Each method has its own file, prompt, evidence contract and on/off CLI flag.
None is imported or called by either core phase.

| Flag | File | Result |
| --- | --- | --- |
| `--dna` | [dna/dna.py](dna/dna.py) | Actor–concept–stance statements and actor agreement/disagreement edges (Leifeld) |
| `--sna` | [sna/sna.py](sna/sna.py) | Explicit directed ties and unique-neighbor in/out degree (White) |
| `--controversy` | [controversy/controversy.py](controversy/controversy.py) | Issues, rival claims and human/nonhuman mediators (Venturini & Munk) |
| `--rdf` | [rdf/rdf.py](rdf/rdf.py) | N-Triples graph of step-specific mentions and cross-step candidate links |

See [the run commands](../../README.md). Each selected method reads the same
project's completed Phase 1 and Phase 2 checkpoints read-only. The first three
code source text, transcript and available media descriptions; RDF additionally
extracts mentions independently from the integrated Phase 1 and Phase 2 outputs.
Each row retains its source ID, exact quoted evidence and step name. Generated
descriptions are not independent confirmation. Every finding is provisional.
No corpus-size, public-opinion, actual alliance or causal claim is inferred.

The RDF graph links mentions with the same Unicode-normalized, case-insensitive
label and kind across different steps using `candidateSameLabel`, not `owl:sameAs`.
It intentionally does not merge entities or guess synonyms. The label, step,
source ID and exact passage are attached to each mention; use the companion JSON
for model and prompt provenance. This is a conservative first candidate graph,
not entity resolution. RDF and the other methods do not depend on one another.

The JSON files are readable research artifacts, not validated findings. Use a
separate output directory for each project/model/run; rerunning a selected
method replaces its file only on success. A failed method returns a nonzero
exit status and does not stop the other selected methods. Phase 3 is corpus-level
and reruns the selected methods; the core checkpoints are unaffected.

## Method references

- Philip Leifeld (2017), Discourse Network Analysis: Policy Debates as Dynamic
  Networks, in *The Oxford Handbook of Political Networks*.
- Harrison C. White (2008), *Identity and Control*, 2nd edition.
- Tommaso Venturini and Anders Kristian Munk (2022), *Controversy Mapping:
  A Field Guide*. See [detailed proposal](CONTROVERSY_MAPPING.md).

These are initial coding instruments, not full implementations of the authors'
theories. Review real samples manually before adopting them for research.

Use `--enable dna sna controversy rdf` as an alternative to the individual flags.
Repeat `--source SOURCE_ID` to limit the corpus; otherwise all completed project records are selected.
The `run.json` manifest records the input digest, selected source IDs, prompt hashes and method outcomes.
For controversy mapping, record the issue, time window, platforms, sampling criteria and positionality before selecting sources.
