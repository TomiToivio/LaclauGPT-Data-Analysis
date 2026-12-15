# ManifestoBERTa-style policy coding — optional Phase 3 analytical strategy

An optional analytical strategy for the LaclauGPT pipeline. **Disabled by default**; a researcher
selects it explicitly for a project whose question concerns comparative policy coding. It runs
only on *finished* core Phase 1/2 results and writes its own provisional rows; its absence or
failure never blocks the core.

## Theory

The strategy applies the **Manifesto Project's (MARPOR/CMP) category scheme** — the comparative
coding of party positions on policy domains (economy, welfare, external relations, freedom and
democracy, political system, fabric of society, social groups, technology and infrastructure) —
as operationalised by fine-tuned BERT models over manifesto sentences, of which
**ManifestoBERTa** (Canete-Sifuentes et al., 2022, *MANIFESTO-MODELS*) is a representative
instance. The strategy records, per record, the policy domains the record itself addresses and
the stated stance (support/oppose/neutral) on each. It is deliberately phrased as
*ManifestoBERTa-style*: the extraction uses the shared LLM provider bound to the manifestocode
scheme, and the dominant domain is computed deterministically after extraction; the strategy does
not require a local model download and does not claim the text was machine-classified by a
specific fine-tuned model.

## References

- Volkens, A., Burst, T., Krause, W., Lehmann, P., Matthieß, T., Merz, N., Regel, S., Weßels, B.
  & Zehnter, L. (2020). *The Manifesto Data Collection. Manifesto Project (MRG/CMP/MARPOR)*.
  Wissenschaftszentrum Berlin für Sozialforschung (WZB).
- Canete-Sifuentes, L., Monjaras, R., Ramirez-Banda, G., Villarreal, F., Sanchez, A. & Montes-y-
  Gómez, M. (2022). *MANIFESTO-MODELS: A Manifesto Coding Framework for Policy Positions using
  Transformer-based Active Learning* (ManifestoBERTa). WZB Berlin Social Science Center.
- Budge, I. et al. (2001). *Mapping Policy Preferences: Estimates for Parties, Electors, and
  Governments 1945–1998*. Oxford University Press.

## Limitations

- The category scheme was built for party manifestos; applying it to general political discourse
  is an adaptation, so every code is provisional until human validation.
- The strategy does not infer electoral alignment, coalition membership or voting intention from a
  name, a handle or a platform.
- A report of another actor's manifesto is reported, not endorsed; stance is coded from the
  record's own stated position.
- The dominant domain is a deterministic count within the record, not a claim about the party or
  the electorate.
- No local model download is required; the strategy is model-agnostic over the shared provider.

## Human validation

Every result is written as `PROVISIONAL`; a **human-in-the-loop** reviewer accepts, rejects or
revises each coding. The model's reported confidence is a self-report and is kept apart from
verification. Evidence validation is mechanical: a quotation must occur verbatim in the section
the strategy cites. Category codes are a researcher's provisional assignment guided by the
scheme, not an output of a fixed classifier.

## Scope and evidence

- Phase 3, optional, explicitly selected, independently versioned
  (`manifestoberta-output/0.1.0`).
- Reads only finished core records for the configured project; writes only its own strategy rows.
- Per-claim verbatim evidence is mandatory (see `contract.py`).
- No CDA, no Assemblage Theory, no ontology expansion of the core.

LaclauGPT