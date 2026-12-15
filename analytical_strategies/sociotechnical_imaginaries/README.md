# Sociotechnical Imaginaries (Jasanoff) — optional Phase 3 analytical strategy

An optional analytical strategy for the LaclauGPT pipeline. **Disabled by default**; a researcher
selects it explicitly for a project whose question concerns collective visions of techno-scientific
futures. It runs only on *finished* core Phase 1/2 results and writes its own provisional rows;
its absence or failure never blocks the core.

## Theory

The strategy applies Sheila Jasanoff's concept of **sociotechnical imaginaries** (Jasanoff & Kim
2009, 2015): collectively held, institutionally stabilised visions of desirable futures that are
bound to scientific and technological projects. An imaginary is not a bare promise or a private
hope; it is a publicly performed, institutionally carried vision that enrolls actors and
justifies investment, regulation and exclusion. The strategy reads one record for the future it
stages, the science/technology bound to that future, the carriers imagined to bring it about, and
any counter-imaginary staged against it.

## References

- Jasanoff, S. & Kim, S.-H. (2009). Containing the Atom: Sociotechnical Imaginaries and Nuclear
  Power in the United States and South Korea. *Minerva* 47(2), 119–146.
- Jasanoff, S. & Kim, S.-H. (eds.) (2015). *Dreamscapes of Modernity: Sociotechnical Imaginaries
  and the Fabrication of Power*. University of Chicago Press.
- Jasanoff, S. (2015). Future Imperfect: Science, Technology, and the Imaginations of Modernity.
  In Jasanoff & Kim (eds.), *Dreamscapes of Modernity*.
- Hilgartner, S. (2015). Capturing the Imaginary: Vanguards, Visions and the Synthetic Biology
  Revolution. In Jasanoff & Kim (eds.), *Dreamscapes of Modernity*.

## Limitations

- Imaginary is a collective, institutional concept: one record is one articulation, not proof of
  stabilisation; claims about institutional stability need corpus-level evidence beyond this
  strategy.
- The strategy does not infer that a vision is actually implemented, funded or dominant.
- A technology is bound to a vision only when the record itself joins them; the coupling is never
  inferred.
- Counter-imaginaries must be staged as alternative futures; disagreement alone is not one.
- Finnish/English provenance: the codebook is provisional and the human review gate must confirm
  each imaginary label.

## Human validation

Every result is written as `PROVISIONAL`; a **human-in-the-loop** reviewer accepts, rejects or
revises each row. The model's reported confidence is a self-report and is kept apart from
verification. Evidence validation is mechanical: a quotation must occur verbatim in the section the
strategy cites.

## Scope and evidence

- Phase 3, optional, explicitly selected, independently versioned
  (`sociotechnical_imaginaries-output/0.1.0`).
- Reads only finished core records for the configured project; writes only its own strategy rows.
- Per-claim verbatim evidence is mandatory (see `contract.py`).
- No CDA, no Assemblage Theory, no ontology expansion of the core.

LaclauGPT