# Formula of Populism (Palonen) — optional Phase 3 analytical strategy

An optional analytical strategy for the LaclauGPT pipeline. **Disabled by default**; a researcher
selects it explicitly for a project when the project-level question is about the form of populist
articulation. It runs only on *finished* core Phase 1/2 results and writes its own provisional
rows; its absence or failure never blocks the core.

## Theory

The strategy operationalises Emilia Palonen's reading of populism as a **form of political
articulation**, developed in the Helsinki political-theory tradition (politics as contingency,
following Laclau's conception of the political). Populism here is not a positive ideology, a party
family or an empirical property of actors; it is a way of constructing "the people" as a unified
popular subject and opposing it to an establishment across a political frontier. The core Phase 2
analysis already performs Laclau's own reading of articulation, equivalence and political
frontiers; this strategy adds Palonen's specific formula — people/elite construction, popular
actor, claimed demand — as a separate, independently versioned output on top of the same records.

## References

- Palonen, E. (2018). Performing the neoliberal condition: The case of Podemos. *Arena Journal*.
- Palonen, E. (2019). Politics, Populism and the People: The 2019 European elections in Hungary
  and Poland. *Populismus Working Papers* / University of Helsinki.
- Palonen, E. (2021). State of the art in populism studies: The case of parties and think tanks
  in Hungary and Poland. *Populismus* (working paper series).
- Palonen, E. & Saresma, T. (eds.) (2017). *Jätkät & jytkyt: Perussuomalaisten ja
  populismin sosiologiaa*. Vastapaino.
- Laclau, E. (2005). *On Populist Reason*. Verso.

## Limitations

- The label "populist" is applied from the **form** the record stages, never from the identity of
  the speaker; an institutional actor can stage a people/elite frontier, and a party label in the
  text is one datum rather than evidence of the form.
- The strategy does not infer party membership, electoral alignment or voting behaviour from a
  name, a handle, a platform or the core summary.
- Finnish/English discourse: the people/elite frontier is language-specific vocabulary-dependent;
  the codebook is provisional and the human review gate must confirm each construction label.
- One record is one data point: the formula is a property of an articulation, so counts over many
  records are descriptive, not causal.

## Human validation

Every result is written as `PROVISIONAL`; a **human-in-the-loop** reviewer accepts, rejects or
revises each row. The model's reported confidence is a self-report and is kept apart from
verification. Evidence validation is mechanical: a quotation must occur verbatim in the section the
strategy cites.

## Scope and evidence

- Phase 3, optional, explicitly selected, independently versioned (`formula_of_populism-output/0.1.0`).
- Reads only finished core records for the configured project; writes only its own strategy rows.
- Per-claim verbatim evidence is mandatory (see `contract.py`).
- No CDA, no Assemblage Theory, no ontology expansion of the core.

LaclauGPT