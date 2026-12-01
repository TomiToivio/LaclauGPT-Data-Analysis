## Discourse Network Analysis as a Phase 3 module (1 December 2026)

Phase 3's `dna/dna.py` was always one of the optional extensions in issue #675. This file states the method and
the proposed coding prompt for it, from the three approved sources. It does **not** replace
[`docs/DISCOURSE_NETWORK_ANALYSIS.md`](../../../../docs/DISCOURSE_NETWORK_ANALYSIS.md), which stays the authoritative
statement schema and interoperability contract; this is the theory-and-prompt layer above it.

**Page citations are pages of the supplied PDFs**, not publisher pages, so each claim can be checked against the
file.

## 1. The three sources

**Leifeld, P. (2017). "Discourse Network Analysis: Policy Debates as Dynamic Networks."** In Victor, Lubell and
Montgomery (eds.), *The Oxford Handbook of Political Networks*, ch. 25. Oxford University Press. (30 pp,
author's accepted manuscript from Glasgow eprints.) The method statement.

**Leifeld, P. (2020). "Policy Debates and Discourse Network Analysis: A Research Agenda."** *Politics and
Governance* 8(2): 180–183. The editorial that takes stock of the method's research frontiers.

**"Discourse Network Analysis and its Use in Education"** (23 pp) — an applied paper that restates the method as
**ten steps** and works through a higher-education policy case. Valuable precisely because it is applied: it
shows where the coding decisions actually bite.

## 2. What DNA is

Political discourse is "the verbal interaction between political actors", and actors "make normative claims
about policies conditional on each other", which "renders discourse a dynamic network phenomenon"
(Leifeld 2017: 2). The method is therefore "a combination of content analysis and dynamic network analysis"
(ibid.).

The basic unit is the **statement**, and it has four variables (Leifeld 2017: 6–7):

```text
actor      who speaks — a person or organisation
concept    what is talked about, including policy preferences or arguments (2020: 2)
agreement  support or rejection of that concept
time       when the statement was made
```

A statement must be **public** to count: "only public claims will be instrumental for the goals actors want to
pursue in a discourse" (2017: 3). Statements are annotated per document, and the annotation is
"category-based content analysis" combined with network analysis (2017: 6).

Six descriptive transformations follow from the coded statements (Leifeld 2017: 8):

| Transformation | What it shows |
| --- | --- |
| Affiliation network | actors and the concepts they use (two-mode, positive and negative separately) |
| Actor congruence network | two actors are tied when they co-support or co-reject the same concept |
| Actor conflict network | two actors are tied when they take opposite stances on the same concept |
| Concept congruence network | concepts used the same way by the same actors |
| Time window network | the same structures, sliced by period |
| Attenuation network | how ties decay or persist across time |

The congruence tie is defined on agreement, not on co-occurrence: "a tie is established (or its edge weight is
increased by 1) every time two actors refer to the same concept both in a positive way or both in a negative
way" (2017: 10), normalised by the number of concepts each actor uses (2020: 2). What the networks then reveal
is "the structure of advocacy coalitions or discourse coalitions, polarization and consensus formation, and
underlying endogenous processes like popularity, reciprocity, or social balance" (2017: 2).

## 3. The ten steps, and the two that decide quality

The applied source states the workflow as ten steps (Education paper: 5, Box 1):

1. Define the scope and boundaries of the debate.
2. Identify suitable text sources and arenas.
3. **Deduce beliefs from technical background reading.**
4. Annotate statements in the text data.
5. **Refine the coding framework inductively.**
6. Export the set of statements as networks.
7. Analyse affiliation networks.
8. Analyse actor networks.
9. Analyse concept networks.
10. Analyse temporal change in the network structure.

Steps 3 and 5 are the ones an LLM must not be allowed to skip, and they pull in opposite directions: the
concept list must come **from the theory and the domain literature**, not from the model's imagination, and it
must then be **allowed to change** as the texts reveal concepts the framework missed. A model that invents a
concept list in one pass has done neither.

Two further operational warnings matter for any automated implementation:

- **Dimensionality.** "A discourse network analysis based on a single policy conflict is necessarily
  one-dimensional because there is inevitably at most one coalition in favour of the policy and at most one
  coalition rejecting the policy" (Education paper: 6). Scope decides whether the finding "two coalitions
  exist" is a result or a tautology.
- **Profile, not frequency.** "The rate at which an actor uses the same concept rarely contains any useful and
  unbiased information… the profile of ties, that is, which concepts the actor evaluates positively, which ones
  negatively, and which ones not at all, is usually more important and less biased by external factors than the
  frequency of each statement" (Leifeld 2017: 9). A coder that weights by how often a concept recurs is
  importing an artefact of journalism, not a property of the debate.

## 4. The boundary with Phase 2, already stated in the repository

`docs/DISCOURSE_NETWORK_ANALYSIS.md` §"Methodological boundary" already fixes the right guard, and it should not
be renegotiated here:

> DNA network structure is descriptive evidence. Actor congruence is not automatically a chain of equivalence;
> concept centrality is not automatically a nodal point; cross-coalition breadth is not automatically an empty
> signifier; and network conflict is not automatically a Laclaudian antagonistic frontier.

That is the same rule as the Phase 3 theory boundary: DNA is a formal network method rooted in the policy-process
and advocacy-coalition literature, not Laclau and Mouffe. It may compare with, or challenge, a Phase 2 reading —
it may not produce one.

## 5. Proposed coding prompt for the Phase 3 DNA step

The step consumes canonical records (not Phase 2 output) and produces `DNAStatementCandidate` objects in the
existing schema, with evidence spans. The prompt's job is steps 3–5 of the ten, with abstention.

> You are coding statements for a discourse network analysis (Leifeld 2017). You are given a concept list, a
> text, its metadata and its source id.
>
> **Code statements, not summaries.** A statement is one actor taking one stance on one concept at one time.
> For each statement record: the actor exactly as the text names or identifies them; the concept from the
> supplied list; the stance (support or reject); and the source id.
>
> **Use the supplied concept list.** The list was deduced from the domain literature in advance. Code only
> concepts on it. If the text carries a concept the list lacks, do not invent a replacement: record it in a
> separate `proposed_new_concepts` list with the wording that carries it, so a researcher can decide whether to
> extend the framework.
>
> **Abstain rather than force.** If an actor's stance on a concept is unclear, conditional, mixed, or merely
> mentioned without evaluation, set the stance to abstain and say why. Neutral mention is not support. A
> question is not a rejection. Do not infer a stance from the actor's identity, party or known position.
>
> **Attach evidence.** Every statement carries the shortest quotation that shows actor, concept and stance
> together. If you cannot quote it, you cannot code it.
>
> **Do not weight by frequency.** Record the profile — what this actor supports, rejects and leaves open — not
> how often each concept recurs. Repetition in a text is usually a property of the medium, not of the debate.
>
> **Do not interpret.** No coalitions, no polarisation scores, no equivalence chains, no nodal points, no
> ideology labels. Those are derived later, by network analysis and by Phase 2, and must not be smuggled in at
> the coding stage.
>
> Return: statements, `proposed_new_concepts`, and a list of passages you could not code with the reason.

### What the step then does with it

The statements go through the existing `dna` pipeline: `actor_concept_matrix`, the congruence and conflict
projections, fixed time windows, and `coverage_summary` for the abstention and unknown-stance rate. Temporal
models (ERGMs, relational event models, stochastic block models) stay out until coding has been validated
against human-coded material (per `docs/DISCOURSE_NETWORK_ANALYSIS.md` §"Validation expectations").

## 6. Acceptance criteria

- [ ] The concept list is an input to the step, not an output of the model; a run with no codebook refuses
      rather than inventing one.
- [ ] `proposed_new_concepts` is recorded and reviewed; the codebook version changes only by a researcher
      decision.
- [ ] Abstention is a first-class result and is reported as a rate, not hidden by dropping rows.
- [ ] Every statement has an evidence span; a coder that returns a statement without one fails validation.
- [ ] A test proves frequency does not change the statement set: a text that repeats one concept ten times
      yields the same statements as a text that says it once.
- [ ] A test proves no network-derived interpretation is written at coding time (no coalition, no polarisation,
      no equivalence, no nodal point in a statement record).
- [ ] Precision/recall or agreement against a human-coded sample is reported before any publication-facing use.

## 7. References

Leifeld, P. (2017). Discourse Network Analysis: Policy Debates as Dynamic Networks. In J. N. Victor, M. N.
Lubell and A. H. Montgomery (eds.), *The Oxford Handbook of Political Networks*, ch. 25. Oxford: Oxford
University Press.

Leifeld, P. (2020). Policy Debates and Discourse Network Analysis: A Research Agenda. *Politics and Governance*
8(2): 180–183. DOI: 10.17645/pag.v8i2.3249.

"Discourse Network Analysis and its Use in Education" (applied paper, 23 pp; supplied as a PDF without a
publication header).

The method's own lineage, which a Phase 3 module should cite directly rather than through Leifeld: Sabatier and
Jenkins-Smith (advocacy coalition framework); Leifeld and Haunss (2012) on discourse networks and
argumentative structures; Leifeld (2013, 2016) for the applied DNA sequence; and Leifeld's `rDNA` /
`DiscourseNetworkAnalyzer` tooling for the `.dna` interchange format already supported by this repository.
