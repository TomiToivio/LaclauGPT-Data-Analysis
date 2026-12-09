# Controversy mapping: the statement layer of a dispute

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. The method
note [controversy_mapping.md](controversy_mapping.md) remains the authority for the full cartography;
this README describes what the code does.

## Theory and research questions

Controversy mapping follows disputes rather than classifying actors. A dispute is bounded by a question,
a period and a set of venues; claims are followed across speakers, documents and devices; and the map is
read as a network only after the statements that create each tie have been reviewed
(Tommaso Venturini and Anders Munk, *Controversy Mapping: A Field Guide*, 2022,
[Wiley](https://www.wiley.com/en-us/Controversy%2BMapping%3A%2BA%2BField%2BGuide-p-9781509544523)).

This strategy automates the **statement layer** of one record:

1. What is the dispute about, stated as a question?
2. Which claims are made, by whom, and how does the record attribute them?
3. Which alliances and which oppositions does the record actually state?
4. What would a reader need that the record does not supply?
5. Which venues stage the dispute?

It deliberately stops before visual network analysis. A network is a reading of the statement table, not
a substitute for it, and this repository's deterministic DNA strategy and Stage 3 exporters are where
graphs are built.

## References

- Tommaso Venturini and Anders Munk, *Controversy Mapping: A Field Guide* (2022),
  [Wiley](https://www.wiley.com/en-us/Controversy%2BMapping%3A%2BA%2BField%2BGuide-p-9781509544523),
  especially chs. 4–7 on actor-networks, digital traces, curation and visual network analysis.
- [controversy_mapping.md](controversy_mapping.md) in this directory — the method summary, the
  cartographer's creed, data requirements, feasibility criteria, output specification and review gates.
  Further scholarly sources will be supplied later; nothing here claims to be a complete
  operationalisation.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`.
Quotations must be verbatim spans of those sections; otherwise the record fails and the batch continues.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "question": "…",
  "claims": [{"claim_id": "c1", "statement": "…", "actor": "…", "attribution": "stated",
              "evidence_ids": ["e1"]}],
  "alliances": [{"source": "…", "target": "…", "basis": "…", "evidence_ids": ["e1"]}],
  "disagreements": [{"claim_a": "c1", "claim_b": "c2", "axis": "…", "evidence_ids": ["e1"]}],
  "missing_links": ["…"],
  "venues": ["…"],
  "summary": "…"
}
```

`missing_links` is a first-class field. A controversy map that hides its gaps reads as complete, which is
the failure mode Venturini and Munk warn about.

## Settings and codebook

`settings.example.json` ships disabled; model, tools and storage are configured there. `codebook.json`
indexes attribution modes (stated / reported / attributed / unattributed) and the claim types, and it
says explicitly that it is not a complete operationalisation of the field guide.

## Model, tools, storage

The same three choices as every strategy: an Ollama or Qwen Cloud model, an optional read-only graph
tool (off by default, advisory only), and MongoDB or SQLite. Results are project-scoped and idempotent.

## Execution

```bash
python analytical_strategies/controversy_mapping/controversy_mapping.py --settings <file> --check
python analytical_strategies/controversy_mapping/controversy_mapping.py --settings <file> --dry-run
python analytical_strategies/controversy_mapping/controversy_mapping.py --settings <file> --limit 10
```

## Limitations

- **One record, one dispute.** A controversy spans many records; this strategy produces one statement
  layer, and cross-record assembly is a separate, reviewed step.
- **No sourcing of the claim's own support.** The record's account of evidence is extracted; the
  evidence itself is not verified.
- **Attribution is coarse.** `stated`/`reported`/`attributed` is not a full theory of reported speech.
- **Sampling limits are invisible here.** Platform and selection bias must be recorded at the level of the
  corpus, not the record.

## Human validation

For each claim: is the speaker named in the record, and is the attribution mode right? For each
disagreement: is the opposition stated, or only implied by the analyst? Anything implied belongs in
`missing_links`, not in `disagreements`.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
