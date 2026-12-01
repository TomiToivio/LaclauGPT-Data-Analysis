# Phase 3 — optional research methods

Phase 1 (social semiotics) and Phase 2 (Laclau and Mouffe discourse analysis)
are the complete core. Neither imports this package.

Run only selected methods against a deliberately bounded corpus of completed
core results. All outputs are provisional evidence-linked candidates for human
review, not validated findings. The source and step identify where a quotation
came from; generated analyses are not independent corroboration.

| Switch | File | Output |
| --- | --- | --- |
| dna | dna/dna.py | Actor–claim–stance statements (Leifeld) |
| sna | sna/sna.py | Directed observed actor ties (White) |
| controversy | controversy/controversy.py | Issue–actor–claim relations (Venturini & Munk) |
| rdf | rdf/rdf.py | N-Triples, with cross-step possible matches |

Each file holds its own prompt and small schema. RDF is independent: it extracts
entities from individual core steps, including source text, and links matching
Unicode-normalized labels of the same kind across different steps. Matches are
candidates, never owl:sameAs or automatic identity merges. Different spellings,
translations and homonyms require human review. DNA and SNA outputs are edge
lists, not precomputed centrality or community measures.

```bash
export PHASE3_BASE_URL=http://localhost:11434/v1
python -m analysis.phase_3.extensions \
  --phase1-db data/phase1/results.sqlite \
  --phase2-db data/phase2/results.sqlite \
  --project ai26 --source https://example.org/post/1 \
  --source https://example.org/post/2 \
  --model YOUR_TEXT_MODEL --enable dna sna controversy rdf \
  --output data/phase3/pilot
```

Omit any method from --enable to disable it. Use a fresh output directory for
each corpus/model comparison; each method writes its own file. Both input
databases are opened read-only; results from different projects are not mixed.
No GPU dependencies, RAG, codebooks, or legacy production changes.

For controversy mapping, record the issue, time window, platforms, sampling
criteria and researcher positionality separately before selecting source IDs.
The output supports mapping; it is not an ANT ethnography or a representative
map of the entire controversy. See [method proposal](CONTROVERSY_MAPPING.md).

References:
- Leifeld, P. (2017). Discourse Network Analysis: Policy Debates as Dynamic
  Networks. In *The Oxford Handbook of Political Networks*.
- White, H. C. (2008). *Identity and Control*, 2nd edition. Princeton University Press.
- Venturini, T. & Munk, A. K. (2022). *Controversy Mapping: A Field Guide*. Polity.

Validate on synthetic and authorized real samples before production release.
