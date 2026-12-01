## Social Network Analysis as a Phase 3 module (2 December 2026)

Issue #675 lists `sna/sna.py` as an optional Phase 3 extension. This file states the theory behind it and the
proposed coding prompt, from the approved source. It does not replace the existing network documentation —
[`docs/DISCOURSE_NETWORK_ANALYSIS.md`](../../../../docs/DISCOURSE_NETWORK_ANALYSIS.md),
[`docs/CASTELLS_NETWORK_SOCIETY.md`](../../../../docs/CASTELLS_NETWORK_SOCIETY.md) and
[`docs/AI26_NETWORK_PUBLICATION.md`](../../../../docs/AI26_NETWORK_PUBLICATION.md) — and it does not touch
`laclaugpt/step_07_sna.py`, which is TOMI-LOCKED.

**Page citations are pages of the supplied PDF**, not publisher pages.

## 1. The source

**White, Harrison C. (2008). _Identity and Control: How Social Formations Emerge_. 2nd edition. Princeton:
Princeton University Press.** 451 pp. Eight chapters: Identities Seek Control; Networks and Stories; Three
Disciplines; Styles; Institutions and Rhetorics; Regimes of Control; Getting Action; Overview and Contexts.

This is the theoretical foundation of relational sociology — the book that made "social network" an analytic
object rather than a metaphor — and it is the right source for Phase 3's SNA because it says what a node and a
tie *are* before any software counts them.

## 2. What the theory says

**Identities, not individuals, are the nodes.** "Identity here is not restricted to our everyday notion of
person… I generalize identity to any source of action, any entity to which observers can attribute meaning not
explicable from biophysical regularities" (p. 26); "persons will appear as bundles of identities" (ibid.). The
book opens on the same claim: "An identity emerges for each of us only out of efforts at control amid
contingencies and contentions in interaction" (p. 25), and "before anything else, control is about finding
footings among other identities" (ibid.). Control is not domination; it is positioning.

**The netdom is the unit of context.** "The netdom described in chapter 1 is the local and short-term context
for relations between pairs of identities. These relations are called ties" (p. 44). A netdom is a network *plus*
its domain of activity — so a tie between two actors in a funding relation is a different tie from one in an
electoral relation, even between the same pair.

**A tie is a story about a relation.** "Social networks are traces from dynamics across netdom switchings"
(p. 44), and "a story is a tie placed in context" (ibid.). A co-mention is not a tie. An identity that appears
beside another identity has been observed together; it has not been related. This is the single most important
sentence in the book for an automated pipeline, because co-occurrence is exactly what a language model is
tempted to report as a relation.

**The coding rule makes the network.** "Coding itself commonly derives from a relation between observer and
subject, namely the instruction about the criterion for reporting a tie" (p. 45). Whoever writes the tie
criterion writes the network; that decision must therefore be visible in the record, not buried in a prompt.

**No imposed boundaries.** "We work outward from situations rather than impose boundaries" (p. 17). White
deliberately refuses the bounded "society" as a unit; formations are clouds around situations, not systems with
edges. An SNA step may declare a corpus boundary as an analytic convenience, but it may not present that
boundary as a property of the social formation.

**Anti-reification.** The overview states the stance bluntly: "I have excluded the self and consciousness from my
account as rigorously as I could manage" (p. 358) — identities are processual positions, not psychological
subjects, and networks are traces of process, not structures with causal force of their own. Inferring influence
from topology at the coding stage is a category error, not a shortcut.

## 3. Where this sits relative to Phase 2 and to DNA

| | Unit | Relation | What it answers |
| --- | --- | --- | --- |
| Phase 2 (Laclau and Mouffe) | signifier, demand, frontier | equivalence and difference | by what logic is a division constituted |
| DNA (Leifeld) | statement: actor → concept → stance → time | congruence and conflict on concepts | who lines up with whom on what |
| SNA (White) | identity | tie, typed by netdom, carried by a story | who is related to whom, how, and how that footing is narrated |

Three different objects. The repository's existing rule still governs the crossings: network structure is
descriptive evidence, and "actor congruence is not automatically a chain of equivalence; concept centrality is
not automatically a nodal point" (`docs/DISCOURSE_NETWORK_ANALYSIS.md`). White adds two specific prohibitions of
his own — no co-mention as tie, no imposed boundary — and the SNA step must enforce both.

## 4. Proposed coding prompt for the Phase 3 SNA step

Input: canonical records (source text, metadata, source ids) and a **declared tie criterion** supplied by the
researcher. Output: a network specification, with evidence per node and per edge.

> You are coding a social network from documents, in the relational tradition of Harrison White (2008). You are
> given the documents, their source ids, and the tie criterion: the rule that says what counts as a relation
> between two identities in this study.
>
> **Identities are sources of action.** A node is an entity to which the text attributes action, stance,
> membership, ownership or responsibility — a person, an organisation, an agency, a party, a group, a position.
> Do not make a node out of a topic, a concept, a place or a hashtag unless the text itself treats it as a source
> of action. Name each identity as the text names it.
>
> **A tie is a relation, not a co-mention.** Create an edge only when the text states or clearly implies that one
> identity does something to, with, for or against another. Two identities appearing in the same document, or in
> the same sentence, is not a tie unless the criterion you were given says so. When in doubt, do not create the
> edge; record the co-occurrence separately as unconnected.
>
> **Type every tie by domain.** Say which netdom the relation belongs to — for example funding, regulation,
> electoral competition, employment, coalition, opposition, attribution of blame. The same pair may have ties in
> several domains; those are separate edges.
>
> **Carry the story.** Every edge quotes the shortest passage that shows the relation, and states the relation in
> a verb phrase ("funds", "regulates", "endorses", "accuses"). Every node quotes the passage that establishes it
> as a source of action. An edge you cannot quote is an edge you cannot code.
>
> **Record switchings.** When one identity appears in more than one domain, list the domains. That pattern is a
> finding about the identity's footing, not a duplicate to be merged.
>
> **Declare the reach, not a boundary.** State which documents and arenas the network was built from and how it
> was reached. Do not describe that as the edge of the social formation; it is the limit of the evidence.
>
> **Do not interpret structure.** No centralities, communities, brokers, influence, coalitions or power
> rankings. No equivalence chains, nodal points or frontiers. Coding produces nodes, typed ties and stories;
> analysis happens later and is attributed to whoever performed it.
>
> Return: nodes, edges (with domain, verb phrase, quotation, source id), the domains present, identities with
> switchings, unconnected co-occurrences, and a list of passages you could not code with the reason.

### Output contract

```text
nodes:        identity_id, label, identity_type, evidence_quote, source_ids
edges:        source, target, domain, relation_verb, evidence_quote, source_id, strength(optional), abstain
domains:      the netdoms present in this corpus
switchings:   identity_id -> [domains]
unconnected:  co-occurrences recorded but not coded as ties, with the reason
boundary:     documents and arenas reached, and how
abstained:    passages not coded, with the reason
```

This is a specification, not an implementation: nothing in Phase 3 is built, and `laclaugpt/step_07_sna.py` stays
untouched.

## 5. Fit and cautions

- **Good fit for the corpus, poor fit for the temptation.** The documents already carry the relations (who funds,
  who regulates, who accuses); a model can extract them with evidence. What it will also do, unless stopped, is
  turn co-occurrence into edges and then describe the result as "the network" — the two failures White names.
- **Cost is low, validation is not.** Extraction is cheap; establishing that the tie criterion was applied
  consistently needs human-coded comparison, the same requirement as DNA
  (`docs/DISCOURSE_NETWORK_ANALYSIS.md` §"Validation expectations").
- **The valuable output is the typed edge, not the graph.** A funding tie and an accusation between the same two
  actors are different findings. A pipeline that collapses them has thrown away the analysis to produce a picture.
- **Do not let it become the theory.** SNA describes footing; it does not explain why a frontier is drawn. That
  is Phase 2's question, and the two answers must stay separately attributed.

## 6. Acceptance criteria

- [ ] The tie criterion is an explicit input; a run without one refuses instead of inventing a criterion.
- [ ] A test proves co-mention does not create an edge: two identities in one sentence with no stated relation
      yield one `unconnected` record and zero edges.
- [ ] A test proves an edge without a quotation fails validation.
- [ ] A test proves the same pair with ties in two domains yields two edges, not one merged edge.
- [ ] A test proves no structural claim is written at coding time (no centrality, community, influence,
      coalition, equivalence or frontier in the record).
- [ ] Agreement against a human-coded sample is reported before publication-facing use.

## 7. References

White, H. C. (2008). *Identity and Control: How Social Formations Emerge*. 2nd ed. Princeton: Princeton
University Press.

The relational lineage a Phase 3 module should cite directly rather than through White: Simmel on forms of
association; Granovetter (1973) on the strength of weak ties; Freeman (1979) on centrality; Burt (1992) on
structural holes; Emirbayer (1997) on relational sociology; Tilly (2002) on stories as accounts.
