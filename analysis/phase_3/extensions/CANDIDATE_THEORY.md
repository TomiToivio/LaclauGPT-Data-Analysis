## Candidate theory for Phase 3 — deferred, not adopted (1 December 2026)

Phase 3 is optional and comes after both core phases are robust. This file records the theories that were
considered and deliberately **left out of Phase 2**, with the reason and the page that justifies deferring
them. Nothing here is implemented, and nothing here may be imported by Phase 1 or Phase 2.

The distinction matters because the six approved sources for Phase 2 contain a great deal that is not
Laclauian. Reading them and then quietly importing the Lacanian layer, or a systems-theoretical one, would
turn Phase 2 into a synthesis nobody approved. So each source is assigned a role.

## 1. Luhmann's systems theory

Not in any of the six approved Phase 2 sources, and proposed here for completeness because a project of this
kind will be asked about it.

Why it stays out: Luhmann explains society as communication systems that reduce complexity through
distinctions (system/environment, code/programme); social meaning is not an articulation of demands but an
operation of a system. That is a different account of what meaning *is*, not a vocabulary that can be laid
on top of articulation and antagonism. Mixing them would produce a reading that is neither.

Proposed Phase 3 role: a **comparative** module, not an extension. Ask what a systems-theoretical reading
would say about the same corpus, and report the disagreement. It must never be blended into a Phase 2
record, because a blended record cannot be attributed to a theory.

## 2. The Lacanian layer

Both Jørgensen and Phillips and Glynos and Howarth make the same move visible:

- "Laclau has imported Jacques Lacan's theories, via Slavoj Zizek, in order to develop the concept of the
  subject further" (Jørgensen & Phillips 2002: 53).
- Fantasmatic logics are "predicated on the Lacanian category of enjoyment (*jouissance*)" (Glynos &
  Howarth 2007: 30).
- Stavrakakis's *The Lacanian Left* is explicitly a negotiation of "the affective limits of discourse"
  (Stavrakakis 2007: 75), that is, a Lacanian completion of the project rather than its method.

Proposed Phase 3 role: an **affect and enjoyment** module — what attaches subjects to a discourse, why a
demand is invested libidinally, why an empty signifier can hold. This is a real research question. It is also
a different theory, and it must be added as a separately attributed layer, never as vocabulary sprinkled into
Phase 2 prompts.

## 3. Marchart's post-foundational political ontology

*Thinking Antagonism* reconstructs "a post-foundational ontology of the political" after Laclau's death and
explicitly integrates "other sources of post-foundational political thought — including Foucault, Deleuze,
Negri or Balibar" (Marchart 2018: 13). His "minimal politics" is a claim about the degree zero of politics
as protest (Marchart 2018: 129), not an analytical procedure for a corpus.

Proposed Phase 3 role: **theoretical framing** for the project's own ontology, and a source of hypotheses
about when a request becomes a demand. Not an operational vocabulary.

## 4. Anna Marie Smith's radical democratic imaginary

Smith's book is the most useful sympathetic exposition of Laclau and Mouffe available, and the clearest
account of chains of equivalence at work in a concrete case (Smith 1998: 89). But its argument is normative —
which articulations a radical democracy should prefer — not a method for reading a corpus.

Proposed Phase 3 role: an **interpretive and normative** companion, cited when the project argues about what
the findings mean politically. Not a Phase 2 prompt.

## 5. Rival discourse-analytic traditions

Jørgensen and Phillips's chapters 3 and 4 present Fairclough's critical discourse analysis and discursive
psychology, and place the three traditions on a continuum by how far they treat social practice as discursive
(Jørgensen & Phillips 2002: 46). They are approved as **comparison**, and excluded from Phase 2 because a
record that mixes them cannot say which theory produced which claim.

Proposed Phase 3 role: a **methods-comparison** module — the same item read by three traditions, reported
side by side, differences retained.

## 6. Controversy mapping (Actor-Network Theory and digital methods)

Venturini and Munk's *Controversy Mapping: A Field Guide* (2022) is a **method**, not a theory, and the theory
attached to it is Actor-Network Theory: follow the actors, grant agency to non-humans, weight actors by the
difference they make. That is a fourth ontology, not a Laclauian vocabulary, so it stays out of Phase 2 for the
same reason as the rest — and it is proposed here, in full, with a prompt and an estimate of fit, in
[CONTROVERSY_MAPPING.md](CONTROVERSY_MAPPING.md).

Proposed Phase 3 role: a **bounded case-study atlas** — one to three controversies, never a corpus pass — that
uses Phase 1 and Phase 2 output as raw material but is built from relational evidence and its own vocabulary. It
is the only candidate that answers a question the current pipeline cannot: what a public fight was *about*,
rather than how many documents took part.

## 7. Discourse Network Analysis

Issue #675 has always listed `dna/dna.py` as an optional Phase 3 extension, and it now has its own method file:
[dna/METHODOLOGY.md](dna/METHODOLOGY.md). DNA is a formal network method from the policy-process tradition
(Leifeld 2017, 2020), not a Laclauian vocabulary: it codes statements as `actor → concept → stance → time` and
projects them into congruence and conflict networks. The repository's existing boundary already governs the
relationship — "actor congruence is not automatically a chain of equivalence; concept centrality is not
automatically a nodal point" (`docs/DISCOURSE_NETWORK_ANALYSIS.md`).

Proposed Phase 3 role: a **descriptive network layer** that compares with, or challenges, a Phase 2 reading, and
never produces one. Its hard constraint is that the concept list is deduced in advance and refined by a
researcher, not invented by the model that does the coding.

## 8. Social Network Analysis

`sna/sna.py` is the other optional Phase 3 extension listed in issue #675, and it now has a method file:
[sna/METHODOLOGY.md](sna/METHODOLOGY.md). The source is Harrison White's *Identity and Control* (2008), the
theoretical foundation of relational sociology, and it says what a node and a tie are before any software counts
them: identities are sources of action rather than persons, a tie is a relation carried by a story rather than a
co-mention, ties are typed by the domain of activity they belong to (the netdom), and the coding rule itself
makes the network.

Proposed Phase 3 role: a **descriptive relational layer** with three prohibitions that an automated pipeline will
otherwise break — no co-mention as a tie, no imposed boundary on a social formation, and no structural
interpretation at coding time.

## 9. The rule for Phase 3

Every Phase 3 output must name the theory that produced it, per claim. A comparative module reports
disagreement rather than resolving it. And Phase 3 remains optional: Phases 1 and 2 together are a complete
LaclauGPT run, and no Phase 3 module may become a prerequisite for either.

## References

Glynos, J. and Howarth, D. (2007). *Logics of Critical Explanation in Social and Political Theory*. London:
Routledge.

Jørgensen, M. and Phillips, L. (2002). *Discourse Analysis as Theory and Method*. London: Sage.

Marchart, O. (2018). *Thinking Antagonism: Political Ontology after Laclau*. Edinburgh: Edinburgh University
Press.

Smith, A. M. (1998). *Laclau and Mouffe: The Radical Democratic Imaginary*. London: Routledge.

Stavrakakis, Y. (2007). *The Lacanian Left: Psychoanalysis, Theory, Politics*. Edinburgh: Edinburgh
University Press.
