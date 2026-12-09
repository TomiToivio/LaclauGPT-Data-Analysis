# Political science: actors, institutions, policy positions and competition

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. Role and arena
vocabularies only; no party list, no validated coding scheme.

## Theory and research questions

The strategy applies a mainstream political-science reading to AI discourse, building on the parliamentary
arena of the EP24 case and on prospective FI27 material:

1. Which **actors** does the record name, with which institutional role?
2. Which **policy positions** are attributed, to whom, and on whose account?
3. Which **institutions** does the record treat as the decision site?
4. Which **competition** — electoral, policy, budgetary — does it stage, and over what?
5. Which **arena** is the record speaking from?

EP24 and FI27 context matters for interpretation, not for configuration: FI27 is a within-study Finnish
arena of AI26, and EP24 is a historical case. The strategy reads the project it is configured for and does
**not** create a project, launch reprocessing or move restricted data. Authorised EP24 reprocessing, when
a researcher wants it, is a separate reviewed operation.

## References

- The EP24 case and its published results (DOI [10.20901/an.23.06](https://doi.org/10.20901/an.23.06)),
  which define the parliamentary coding experience this strategy inherits.
- The AI26 project plan and the FI27 merge decision (within-study partition, provenance tag) — the
  authoritative statements of what the Finnish arena is.
- Comparative-politics conventions for party and institutional categories; the strategy records the
  record's own designations rather than imposing a canon.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`.
Quotations must be verbatim spans. Names, titles and designations are recorded verbatim and are not
normalised here: label normalisation is a separate, reviewed operation with its own registry.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "actors": [{"name": "…", "role": "ministry", "designation": "…", "evidence_ids": ["e1"]}],
  "positions": [{"issue": "…", "position": "…", "actor": "…", "attribution": "stated",
                 "evidence_ids": ["e1"]}],
  "institutions": ["…"],
  "competitions": [{"between": ["a", "b"], "over": "…", "evidence_ids": ["e1"]}],
  "arena": "parliamentary",
  "summary": "…"
}
```

## Settings and codebook

`settings.example.json` ships disabled and targets the AI26 project. `codebook.json` defines the actor
roles and arenas. It carries no party list on purpose: a party list invented in a configuration file
would silently normalise names that the label-curation step is supposed to decide.

## Model, tools, storage

Ollama or Qwen Cloud; optional read-only graph tool (off by default); MongoDB or SQLite. Results are
project-scoped, idempotent, and never written into the core record.

## Execution

```bash
python analytical_strategies/political_science/political_science.py --settings <file> --check
python analytical_strategies/political_science/political_science.py --settings <file> --dry-run
python analytical_strategies/political_science/political_science.py --settings <file> --limit 10
```

## Limitations

- **No party inference.** If the record does not state a party, the strategy records none; a party-level
  count built from these rows inherits that gap.
- **Arena is coarse.** One label per record; a record can stage two arenas at once.
- **Institutions are named, not modelled.** No formal veto-player or agenda-setting analysis is performed.
- **One record.** Coalition structure and competition are corpus-level phenomena.
- **Language.** English output over Finnish material, with Finnish designations kept verbatim.

## Human validation

Check every actor against the quoted span, then check that the role is the record's, not the reader's.
A position is accepted only if the record either states it or reports it with an identifiable source.
Anything inferred from context belongs in `limitations`.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
