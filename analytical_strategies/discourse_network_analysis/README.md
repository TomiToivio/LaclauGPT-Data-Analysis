# Discourse Network Analysis: attributed statements and deterministic measures

**Status:** experimental optional strategy, **disabled by default**, outputs `PROVISIONAL`. Concept
vocabulary is corpus-specific and is not yet stabilised.

## Theory and research questions

Discourse Network Analysis rests on a small unit: a speaker, a consistently formulated proposition, a
stance on it, and a time (Philip Leifeld, "Discourse Network Analysis: Policy Debates as Dynamic
Networks", 2017, [DOI](https://doi.org/10.1093/oxfordhb/9780190228217.013.25); reference implementation
[leifeld-lab/dna](https://github.com/leifeld-lab/dna)). Everything else — actor–concept affiliation,
congruence and conflict — is computed from that table.

The strategy asks of one record:

1. Which statements does it attribute, to whom, about which concept, with which stance?
2. Which actors and concepts does the table actually contain?
3. What do the deterministic measures say: counts per actor and concept, stance distribution, agreeing
   and conflicting actor pairs?

It keeps two kinds of claim apart in the output: `statements` is an extraction (and may be wrong),
`measures` is arithmetic over that extraction (and can only be misconceived, not miscalculated). The
model is told to leave `measures` empty, and the strategy **overwrites** it after validation, so a
model can never supply a number that the arithmetic owns.

## References

- Leifeld, "Discourse Network Analysis" (2017), as above; `leifeld-lab/dna` for the method's reference
  implementation and export conventions.
- The repository's deterministic DNA plugin (`analysis/phase_3/dna/dna.py`) and its
  `ai26_dna_graph_input` adapter, which remain the model-free baseline in this repository.
- The core pipeline's own discourse fields, which this strategy may cite but never replaces.

## What it reads, and what it may quote

Completed core results for one project; `content.title`, `content.text`, `core.analysis.summary`. Every
statement must carry a verbatim quotation; a stance the text does not support must be coded `unclear`,
which is a legitimate and frequent answer.

## Output schema

```json
{
  "evidence": [{"evidence_id": "e1", "source_id": "…", "stage": "content.text", "quote": "…"}],
  "limitations": ["…"],
  "statements": [{"statement_id": "s1", "actor": "…", "concept": "…", "stance": "support",
                  "stated_at": "2026-11-02", "evidence_ids": ["e1"]}],
  "actors": ["…"],
  "concepts": ["…"],
  "measures": {
    "statements": 3,
    "actors": {"…": 2},
    "concepts": {"…": 2},
    "stances": {"support": 2, "unclear": 1},
    "agreement_pairs": [["a", "b", "concept", "support"]],
    "conflict_pairs": [["a", "c", "concept"]],
    "computed": "deterministic; derived only from the statements above"
  },
  "summary": "…"
}
```

`actors`, `concepts` and `measures` are filled by the strategy's `postprocess` hook and are not model
output.

## DNA/rDNA feature parity research

This strategy is a minimal DNA-compatible statement layer, not a complete DNA/rDNA implementation. The
feature inventory, licence audit, canonical mapping, ranked backlog and synthetic parity test plan are in
[DNA_FEATURE_PARITY.md](DNA_FEATURE_PARITY.md). It is a research document: no advanced DNA/rDNA feature is
implemented or enabled by it.

## Interoperable export

Every result is an envelope (`strategy-result/1`) stored in MongoDB or SQLite and exportable to CSV with
the statement table as JSON in the `output_json` column. That is a documented, stable, lossless export of
this repository's own schema. DNA's own interchange format is **not** implemented here; producing it would
be a separate, reviewed change with the method's author's conventions in front of it.

## Settings and codebook

`settings.example.json` ships disabled. `codebook.json` fixes the stance vocabulary and the statement
rules; it deliberately does not fix the concept list, because that has to be stabilised on a reviewed
sample rather than invented in a configuration file.

## Model, tools, storage

Ollama or Qwen Cloud; optional read-only graph tool (off by default); MongoDB or SQLite. Idempotent,
project-scoped writes.

## Execution

```bash
python analytical_strategies/discourse_network_analysis/discourse_network_analysis.py \
    --settings <file> --check
python analytical_strategies/discourse_network_analysis/discourse_network_analysis.py \
    --settings <file> --dry-run
python analytical_strategies/discourse_network_analysis/discourse_network_analysis.py \
    --settings <file> --limit 10 --csv out/dna-statements.csv
```

## Offline corpus projections (hub #266; Analysis #838)

The existing per-record extraction and prompt remain unchanged. The separate explicit corpus subcommand
accepts JSONL containing existing canonical `DiscourseStatement` records (not raw strategy envelopes).
Use an authorized local export with stable actor/concept IDs, evidence and project IDs; no automatic
label matching or model calls. The command produces a new versioned derived report `dna-corpus/1`,
not a change to the canonical record or strategy-result envelope.

```bash
python analytical_strategies/discourse_network_analysis/discourse_network_analysis.py corpus \
    --input data/reviewed-statements.jsonl --project-id ai26 \
    --start 2026-01-01T00:00:00+00:00 --end 2026-02-01T00:00:00+00:00 \
    --window-days 7 > data/dna-corpus.json
```

Reviewed/validated rows only by default; `--include-provisional` is exploratory and explicitly
labelled. Rejected, uncoded and inconsistent statements are excluded. Mixed/missing project IDs and
duplicate source URL + statement ID are errors; repeated statements with different IDs remain counts.
Input authorization and evidence verification remain caller responsibilities. Keep reports in private
runtime storage. Windows are half-open UTC intervals; missing dates are counted separately.

Outputs include stacked support/opposition affiliation counts, actor congruence/conflict and concept
congruence/conflict edges, coverage/exclusion counts, statement references and optional fixed-window
reports. Existing binary projection functions supply the arithmetic: same-stance count products for
congruence, cross-stance products for conflict, no self-edges. JSON-safe edge lists are a descriptive
intermediate product, not yet a full AnalyticalGraph export. Existing GraphML/rDNA adapters remain
separate. No upstream code copied or new dependency.

### Reference feature inventory and remaining parity

Pinned upstream [DNA/rDNA source](https://github.com/leifeld-lab/dna/tree/df42fa7bf7cdcf3b72fc40f604a0619ab1fc55f0).
Relevant paths identified in prior audit: `dna/src/main/java/model/Statement.java`, `StatementType.java`,
`Coder.java`, `dna/src/main/java/dna/export/Exporter.java`, `Matrix.java`, `Polarization.java`,
`rDNA/rDNA/R/dna_network.R`, `dna_backbone.R`, `dna_polarization.R`.
The repository's existing `docs/methods/dna_compatibility.md` and `scripts/r/rdna_interop.R` are the
baseline; no claim of executable reference parity yet.

| Feature | Status |
| --- | --- |
| Evidence-linked statement coding, typed canonical fields | Existing |
| Stacked affiliation, actor/concept congruence/conflict | Corpus command reuses existing functions |
| Temporal filtering, fixed windows, reviewed-only selection | Corpus command |
| R round-trip, GraphML and other graph exports | Existing separate adapters; integration/parity pending |
| Coder review and recoding | Coordinate existing review workflow, hub #265 |
| Normalization, polarization, backbones, coalition/community, phase transitions, scaling | Audit and validate separately; no claim of DNA-native coverage |

## Limitations

- **Concept drift.** Two records may phrase the same proposition differently; counts are only comparable
  after a reviewed concept list exists.
- **Stance extraction is the weak link.** `unclear` is honest but reduces the network to nothing; the
  proportion of `unclear` must be reported alongside any tie count.
- **Separate corpus input.** Per-record extraction does not automatically produce a reviewed canonical
  corpus; the offline command requires an authorized canonical statement export.
- **Dates.** Dates come from the record; collection time is never substituted. The offline corpus command requires timezone-aware timestamps.

## Human validation

For each statement: is the speaker named, is the concept wording the corpus's, and is the stance actually
settled by the quoted span? Ties built on `unclear` statements must be dropped before interpretation. The
measures are worth reading only after the statements have been reviewed.

---

**HUMAN-IN-THE-LOOP:** this document is edited collaboratively by the collective intelligence: an
assemblage of Tomi Toivio (tomi.toivio@helsinki.fi) + LaclauGPT + Language + Internet.

LaclauGPT
