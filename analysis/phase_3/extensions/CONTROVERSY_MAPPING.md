## Controversy mapping as a Phase 3 module — proposal, not adopted (1 December 2026)

A fourth candidate for Phase 3, alongside Luhmann, the Lacanian layer, Marchart, Smith and the rival
discourse-analytic traditions. Like them it is **not** Laclau and Mouffe, so it cannot enter a Phase 2 prompt or
a Phase 2 record. Unlike them it is not a theory at all: it is a research method with an ontology attached, and
the ontology is Actor-Network Theory.

**Source.** Venturini, Tommaso and Anders Kristian Munk (2022). *Controversy Mapping: A Field Guide*. Cambridge:
Polity Press. 334 pp. ISBN 978-1-5095-4452-3.

**A note on how this was read.** The supplied PDF is a scan without a text layer, so no page could be quoted
without OCR. The pages cited below were rendered at 170–200 dpi, OCR'd, and read; citations are **PDF page
numbers of the scan** (the printed page numbers are offset by roughly ten). Where I cite a chapter whose pages
I did not OCR, I say so rather than quoting it.

## 1. What the book argues

The object is defined early and precisely: **sociotechnical controversies** — "debates that relate to science
and technology and that take place in public rather than behind closed doors" (p. 23). Not arguments in
general: arguments that are technical *and* public, and therefore recorded.

The book's epistemological position is deliberately placed between two positions it rejects. Philosophical
realism assumes truth is "out there" and controversies dissolve as knowledge grows; relativism assumes truth is
whatever is accepted, and therefore has no reason to take an opponent's argument seriously. Both "belittle the
relevance of controversies" (p. 26). Controversy mapping instead holds that "truth and power are built
together", with the co-production of science and social order (Shapin and Schaffer; Jasanoff, cited p. 26).

On that basis the book states a **cartographer's creed** in seven rules (pp. 26–27), which is the most useful
single page for anyone building a tool that claims to map a debate:

1. Follow the actors — do not presume to know better what belongs to the controversy.
2. Provide weighting — visibility proportional to the difference an actor makes; not every viewpoint
   represented as equally important.
3. State your position — do not pretend to be disinterested.
4. Stay with the trouble — no methodological or theoretical shortcut away from complexity.
5. Follow the medium — use the records the medium itself produces, and study the infrastructures that produce
   them.
6. Draw legible maps — simplification is legitimate only as an aid to navigation, and must be cautious,
   transparent and **reversible**.
7. Open the inquiry — publish data, code and text; invite the people with stakes to participate.

The method then proceeds through three moves that are named in the book's own section titles: from knowledge
claims to debates, from actors to networks, from networks to worldviews (pp. 28–33). The third move carries the
sharpest claim for our purposes: networks "flatten the landscape and hide a crucial feature of sociotechnical
debates, namely the way in which they telescope larger socio-political oppositions into smaller technical
details" (p. 33). A map of who cites whom is not yet a map of what the fight is about.

Two further commitments shape what a mapper may honestly claim:

- **Complicity is unavoidable.** "The question, then, is not how to keep your hands clean, but why get them
  dirty?" (p. 42); maps are "instruments of power" (p. 45), and refusing to acknowledge that produces a worse
  map, not a neutral one.
- **Intervention is the point.** Chapter 9 is titled "Mapmaking as a form of intervention" (p. 239), mapping
  cannot stand above the territory it charts, and the mapper is "in the belly of the monster" (Haraway, cited
  p. 239). Symmetry is practical, not decorative: mapping a fake-news story through both its promoters and its
  debunkers revealed that the story spread more through the debunkers (p. 240).

## 2. The book's own test for whether a controversy is worth mapping

This is the part that matters most for any estimate of fit, because the authors supply their own feasibility
instrument: **four criteria on sliders** (Figure 9, p. 56).

| Criterion | Easier to map ↔ harder | What it decides |
| --- | --- | --- |
| Positions | **Multiple** ↔ binary | "Truly binary controversies are not really in need of mapping… This is when cartography begins to make sense" — as multiplicity rises (p. 57) |
| Temperature | **Hot** ↔ cold | whether the debate is live enough to leave records and to need mediation |
| Expertise | **Specialized** ↔ commonplace | whether a map adds anything a reader could not see unaided |
| Records | **Accessible** ↔ secret | whether the medium can be followed at all (creed rule 5) |

And a warning that any automated version should take seriously: the **hype cycle of controversy mapping**
(Figure 10, p. 63) — initial optimism, a long plateau of disillusionment, then a satisfactory map. The plateau
arrives at a specific question: **where to stop**. "Knowing where to stop is always, at least in part, a
subjective decision" (p. 63, citing Law and Ruppert), bounded by spatial context, affected communities or
medium.

Finally, the output format is specified rather than left to taste: a good **storyline** is unified, clear,
specific, instructive and *politically honest about the intervention it hopes to produce* (p. 235); and the
simplification must be reversible through a **chain of reference** that lets a reader walk back from the story
to the data, the analysis and the protocol (p. 236). A map that cannot be reversed is not a map in this
tradition.

## 3. Proposed Phase 3 prompt: a controversy-mapping step

Not implemented. This is the wording a future `phase_3/extensions/controversy/` step would use, written so the
creed is enforced rather than cited as decoration.

The step's input is deliberately **not** one source. It is a bounded set:

```text
in   the controversy boundary        an issue, a time window, the media/pages included, and why (p. 63)
     N phase-2 records               the discourse analyses of the sources inside that boundary
     phase-1 records                 the social-semiotic analyses and source text for the same sources
     a relation table                who links to, cites, quotes or replies to whom, if the corpus supplies it

out  an atlas specification
     issues, actor/issue table, positions, axes of dispute
     alliances and oppositions, with the evidence for each edge
     the storyline (five characteristics, p. 235)
     the chain of reference (p. 236): every map claim back to source ids
     a declared position: what this map intervenes in (p. 27, rule 3)
     an explicit `unmapped` list: actors, sources and disputes left out (p. 63)
```

### The prompt

> You are mapping one bounded controversy in the manner of controversy mapping (Venturini and Munk 2022), using
> the supplied material and nothing outside it.
>
> **Follow the actors.** Take the positions, actors, alliances and stakes that the material itself evidences. Do
> not decide in advance which side is right, which actors matter, or what the controversy "really" is about. If
> an actor appears in the material, it belongs to the map; if it does not, it does not.
>
> **Provide weighting.** Give each actor and issue a weight in proportion to the difference it makes in the
> supplied material, and state the evidence for that weight: how often it appears, how many other actors relate
> to it, whether others respond to it. Do not represent all positions as equally prominent.
>
> **Separate claims, networks and worldviews.** First state the claims in dispute, in the wording of the actors.
> Then the relations between actors, each with the evidence of the relation. Then, and only where the material
> supports it, the larger opposition that is telescoped into the technical detail.
>
> **Quote and locate.** Every claim, relation and weight points to a source id and, where possible, the wording.
> A reader must be able to walk back from any element of your map to the material that produced it.
>
> **Respect the boundary.** Work only inside the stated controversy boundary. List what you excluded: actors,
> sources and disputes that are outside it, and say what that exclusion could hide.
>
> **State your position.** Say what intervention this map makes in the controversy: whose visibility it raises,
> whose it lowers, and what a reader could do with it.
>
> **Do not** invent relations that the material does not evidence; do not flatten the controversy into two
> sides because two sides are easier to draw; do not produce a single popularity ranking as if it were the
> controversy; do not use the vocabulary of discourse theory here (articulation, nodal point, empty signifier,
> frontier, antagonism) — those readings come from phase 2 and are attributed there.

The last prohibition is the point of the boundary: a controversy map produced by a phase-2 vocabulary would be a
phase-2 analysis wearing a network diagram, and nobody could tell which claim came from which tradition.

## 4. How well would controversy mapping work with LaclauGPT?

**Verdict up front: good as a bounded case study, poor as a corpus-wide default.** It is the Phase 3 candidate
with the highest payoff and the highest cost, and the payoff is concentrated in exactly one place — the
manuscript's discussion, where a project needs to say what a fight was about rather than how many posts said so.

| Dimension | /5 | Why |
| --- | --- | --- |
| Corpus compatibility | 5 | Same sources. Phase 1 and Phase 2 already produce a per-source analysis, which is the raw material a map needs |
| Relational evidence | 2 | The method's evidence is *between* actors — links, citations, replies, mentions. LaclauGPT reads one source at a time and holds no relation table |
| Scale | 2 | The bounding problem (p. 63) makes this a case-study method, not a 100,000-post instrument |
| Theoretical fit | 2 | ANT is a fourth ontology: non-human actants, symmetry, follow-the-actors. Not blendable with articulation and antagonism |
| Automation | 3 | An LLM can extract claims and actors and draft a storyline; weighting (creed rule 2) and symmetry (rule 1) need relational evidence an LLM does not have |
| Added value | 4 | Supplies what the pipeline currently cannot say: the public contest around an issue, and a legible narrative |
| Cost | 2 | Data collection, visualization, iteration. The book documents the plateau of disillusionment itself (Figure 10, p. 63) |

### Where the two genuinely converge

Both refuse a society that is given in advance. Both study the construction of collectives rather than taking
groups as data. Moreno Barreneche's "contest over meaning" (*The Social Semiotics of Populism*, 2023: 72–74)
describes the same territory the mappers call a controversy, from the side of signification. And Laclau's
frontier and ANT's alliance structure are two descriptions of one empirical feature: Laclau asks **by what
logic** a division is constituted, ANT asks **which actors** perform it, with what allies, through what
instruments. Read together they are complementary questions, not rival answers.

### Where they cannot be merged, and why that is the interesting part

- **Actants.** ANT extends agency to non-humans; the Amboseli case maps elephants, fences and field plots as
  parties to the dispute (pp. 28–33). Laclau's apparatus is about signification: "the people" is a discursive
  category, not a coalition of actants. A map with fences in it is not a Laclauian object, and pretending
  otherwise would corrupt both.
- **Who decides the frontier.** For Laclau, antagonism is constitutive and the analyst can name its logic. For
  the mapper, the boundary is an achievement of the actors, and the analyst's job is to "provide weighting" for
  the difference each actor makes (p. 26, rule 2) — not to decide what the fight is really about.
- **Symmetry as a check on Phase 2.** Creed rule 1 forbids presuming what belongs to the controversy. Phase 2's
  vocabulary (empty signifier, chain of equivalence, frontier) presumes a structure to look for. That is exactly
  why a controversy map must *not* be built from Phase 2 concepts: produced independently, the map becomes a
  check on Phase 2's readings, and the disagreement between them is a finding. Produced with them, it is a
  tautology with a network diagram attached.

### The operational gap that decides the estimate

Controversy mapping's evidence is relational and infrastructural: crawled links, mentions, replies, platform
affordances — "follow the medium" (p. 27, rule 5). LaclauGPT's evidence is textual and per-document. Without a
relation table, an LLM asked to "map a controversy" will produce a plausible essay with arrows: weighting
without evidence (rule 2 violated) and a map that cannot be reversed into its data (rule 6 violated). That is
precisely the failure mode the creed exists to prevent, and it is the failure mode an LLM is most prone to.

### Would the object fit? Yes — by the book's own test

Run AI26 through the four feasibility criteria (p. 56): positions are **multiple** rather than binary
(accelerationism, doomerism, AI safety, AI-critical, anti-AI, and the overlaps between them), the debate is
**hot**, the material is **specialized** enough that a map adds something, and the records are **accessible**.
"Truly binary controversies are not really in need of mapping" (p. 57) — AI contestation is not binary. The
object is a good one; the instrument is what costs.

### Recommendation

If Phase 3 adopts it, scope it as **one to three bounded case studies**, not a corpus pass:

1. Fix the boundary explicitly — issue, time window, platforms, and the political character of the exclusion
   (p. 63). This is a researcher decision, not a model decision.
2. Require a relation table as an input (who links to, cites, quotes or replies to whom). Collection already
   owns acquisition; a small export is the cheapest thing that makes the difference between a map and an essay.
3. Produce an **atlas specification**, not a picture: issues, actor/issue table, positions, axes of dispute,
   alliances and oppositions with evidence per edge, a five-characteristic storyline (p. 235), and a chain of
   reference back to source ids (p. 236).
4. Declare the intervention (rule 3, p. 27): whose visibility the map raises or lowers. This is the part most
   likely to be dropped by an automated pipeline and the part the book is least willing to negotiate.
5. Keep it optional and non-prerequisite: Phases 1 and 2 remain a complete run.

## 5. References

Venturini, T. and Munk, A. K. (2022). *Controversy Mapping: A Field Guide*. Cambridge: Polity Press.

Works the book relies on and that a Phase 3 module would have to cite directly rather than through it: Shapin,
S. and Schaffer, S. (1985) *Leviathan and the Air-Pump*; Jasanoff, S. (2004) "The idiom of co-production";
Latour, B. (2005) *Reassembling the Social*; Rogers, R. (2013) *Digital Methods*; Law, J. and Ruppert, E. (2013)
"the social life of methods".
