# Stage 3: Analytical Strategies (Optional/Experimental)

Stage 3 begins with Nico Carpentier’s **discursive-material knot**. A political articulation acquires force through arrangements of people, signs, bodies, devices and institutions. These arrangements also constrain what people can articulate and do. Carpentier’s study of community radio in Cyprus gives the distinction practical stakes. To study participation, one can ask both who gets to define the community and who can actually use the studio and take part in production. Access, interaction and participation in decisions are distinct empirical questions. See *The Discursive-Material Knot* (2017), Platforms 1–3, especially the discussion of sensitizing concepts and the CCMC/MYCYradio case.

This optional stage extends the project’s Anarcho-Computational/Discourse-Theoretical approach. [Stage 1, Multimodal Social Semiotics](https://github.com/TomiToivio/LaclauGPT-Multimodal-Analysis/tree/main/social_semiotics), supplies textual descriptions linked to speech, images, sound and sequence. [Stage 2, Discourse Theory](../discourse_theory/), interprets articulation, equivalence, difference and political frontiers through Laclau and Mouffe. A researcher chooses a Stage 3 strategy when it can answer a further question. Each strategy can use those textual outputs independently and refer back to the original evidence when the description is inconclusive.

## Reading an assemblage through the knot

The Spinoza → Deleuze and Guattari → Hardt and Negri → DeLanda sequence is a reading route through related problems. Its branches offer different explanations of collective action. The following questions operationalize that conversation for this project.

| Theoretical resource | Question to ask of a case | Limit on the inference |
| --- | --- | --- |
| Laclau and Mouffe, *Hegemony and Socialist Strategy* | How does an articulation bring different demands under a common name? Which demand or subject position does that unity exclude? | An equivalential chain requires evidence of political articulation. Shared infrastructure alone cannot establish one. |
| Spinoza, *Ethics*, parts III–IV; Deleuze and Guattari, *A Thousand Plateaus* | Whose capacity to affect or be affected changes when bodies, utterances and technical arrangements come together? Which repeated practice stabilizes that arrangement? | A visible facial expression alone gives insufficient evidence of a change in collective capacity. |
| Hardt and Negri, *Multitude* | How do distinct participants cooperate, and who controls what their cooperation produces? | Laclau’s construction of a people and the multitude’s cooperation across singularities offer competing readings. Look for evidence of representation as well as autonomous coordination. |
| DeLanda, *Assemblage Theory* (2016), introduction and ch. 1 | Which component can move to another arrangement and exercise different capacities? What stabilizes membership or boundaries over time? | Relations of exteriority and emergent capacities introduce realist commitments. A claim about what equipment enables needs evidence about its operation as well as its public meaning. |
| Latour, *Reassembling the Social*; Bennett, *Vibrant Matter* | Trace a specific mediation. What difference does a meter, cable or interface make to the course of action? | ANT follows demonstrable associations. Bennett’s distributed agency raises a further question about material efficacy. Neither warrants attributing an intention to an object. |
| Haraway, “A Cyborg Manifesto”; Hayles, *Unthought* | Where is a human–machine boundary drawn? Across which people and devices are sensing, selection and interpretation distributed? | A depicted hybrid identity and an operational cognitive assemblage require different evidence. |
| Shaviro, *The Universe of Things* | What does a process-oriented, speculative account of experience add to an analyst’s interpretation of an encounter? | Put claims about nonhuman experience in a theoretical memo. The corpus cannot establish that an artifact has subjective experience. |

## Three proposed strategies

Consider a **fictional** council hearing. A developer calls a data centre “energy independence” while displaying a grid map. A resident points to the same map and asks who pays for a new connection. Stage 1 can locate the words, gesture and map in the recording. Stage 2 can examine how each intervention tries to fix the meaning of independence. Stage 3 begins by asking what the map does in this exchange. Its display gives both speakers a common reference. Its appearance alone tells us little about grid capacity or the council’s eventual decision.

### 1. Luhmannian second-order observation

Begin with Niels Åkerstrøm Andersen, *Discursive Analytical Strategies* (2003), ch. 4, especially pp. 78–91, and ch. 5 on combining strategies. An observation indicates one side of a distinction. A second-order observer asks how a communication makes that distinction and what becomes difficult to see through it. Andersen distinguishes form, differentiation, media, semantic and systems analysis. **Form analysis** is the smallest first pilot. A later semantic analysis would need a series of communications to show how a distinction becomes available for reuse.

For each selected communication, identify the observer position, the distinction used, the indicated side and the passage supporting that reading. Mark an inferred opposite as an inference. In the hearing, the developer’s use of “independence” might distinguish local supply from dependence on imports. Check the surrounding speech before accepting that reading. The resident’s reply may reorganize the discussion around who pays. Record an alternative reading and the analyst’s own guiding distinction. The deliverable is a short comparative observation memo. A systems distinction can structure communication without constituting a Laclauian antagonism; a claim about a political frontier requires additional evidence from Stage 2.

### 2. Discourse-theoretical controversy mapping

Follow Venturini and Munk, *Controversy Mapping: A Field Guide*, especially chs. 4–7 on actor-networks, digital traces, curation and visual network analysis. Bound a dispute by question, period and venues. Follow a claim across speakers, documents and devices, recording how it changes at each passage. Retain the origin, direction and date of each association. In the hearing, trace which version of the grid map was shown, who produced it, and whether a later council document takes up either interpretation. Leave missing links visible.

Produce an annotated issue map with evidence for each connection. Add a separately attributed Stage 2 reading where an actor articulates competing demands or draws a frontier. A repost, a quotation and an endorsement have different meanings. Record platform and sampling limits before interpreting a conspicuous cluster or an absent voice. [Venturini and Munk, publisher](https://www.wiley.com/en-us/Controversy%2BMapping%3A%2BA%2BField%2BGuide-p-9781509544523)

See [Controversy mapping: planned analytical strategy](controversy_mapping.md) for the method summary, the book's cartographer's creed, data requirements (especially the relation table), feasibility criteria, output specification and review gates. It is a design note; no code is implemented.

### 3. Discourse-theoretical Discourse Network Analysis

Use Philip Leifeld’s statement-based method. Record a speaker, a consistently defined proposition, the speaker’s stance, the date and the evidence span. Start with the actor–concept affiliation network. Consider a congruence or conflict projection only after reviewing the statements that create each tie. In the hearing, asking who pays leaves the resident’s stance on building the connection unresolved. Preserve that uncertainty. The map can mediate the controversy while the attributed statements supply DNA observations.

Link the reviewed statements back to Stage 2 interpretations of signifiers or chains of equivalence. Two speakers may agree to build the connection while articulating “independence” differently. Retain both readings and report the time window, concept granularity and any source imbalance alongside the graph. [Leifeld, “Discourse Network Analysis: Policy Debates as Dynamic Networks” (2017)](https://doi.org/10.1093/oxfordhb/9780190228217.013.25)

## Implementation plan and review criteria

The optional Stage 3 code is implemented separately; it does not alter Stage 1 or Stage 2 and is disabled by default. See:

- [Discursive-material knot: method note](discursive_material_knot.md)
- [Assemblage Graph Theory: representation and limits](assemblage_graph.md)
- [Discourse Graphs: an optional exchange strategy (#259)](discourse_graphs.md)
- [Can assemblages exhibit Luhmannian systems properties?](luhmann_systems_lens.md)
- [Public, disabled Stage 3 example config](configs/ai26.example.yaml)

The local chain reads completed JSONL, optionally normalizes labels through the pinned merge registry, builds an evidence-only knot, projects an assemblage graph, and writes a manifest plus optional JSON/CSV exports. Optional LLM extraction is blocked pending Tomi’s prompt/code handoff; FalkorDB and GraphRAG remain off by default. The deterministic shell can be reviewed now; the Stage 3 LLM prompt and any scientific interpretation still require Tomi’s handoff.

1. **Manual Luhmann pilot first.** Select a small set of contrasting Stage 1 passages and their Stage 2 readings. Include one ambiguous case. Two readers independently identify the distinction and marked side, then compare their evidence, inferred opposites and disagreements. Retain cases where the distinction cannot be recovered.
2. **Review the handoff with Tomi.** Use the pilot memos to decide what a text-only strategy needs to receive and return. Every proposed observation should point to a source and span or timestamp, identify the interpretation’s author, and expose uncertainty. Tomi supplies the clean system prompts and initial code before agent implementation begins.
3. **Pilot the graph strategies separately.** For controversy mapping, reconstruct one disputed association from its source and identify a missing perspective. For DNA, reconstruct one actor–concept tie from attributed statements, review ambiguous stances and inspect what changes under a different concept grouping. Keep the two graphs distinguishable by their units and edge meanings.
4. **Decide on each strategy independently.** Compare its result with the original Stage 2 reading. Record the question it answered, the evidence it added, unresolved disagreements and the cost of review. Advance a strategy only when a researcher can trace its conclusions back to the source and explain what the strategy contributed. A researcher can finish the analysis after Stage 2.
