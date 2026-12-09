# Controversy mapping: planned analytical strategy

**Status:** design summary, not implemented. This is a candidate Stage 3 strategy for
LaclauGPT, kept outside the default Stage 1–2 pipeline. It should not be coded until the
method and its data requirements have been reviewed and a bounded pilot is agreed.

**Source:** Tommaso Venturini and Anders Kristian Munk, *Controversy Mapping: A Field
Guide* (Cambridge: Polity, 2022), 334 pp. The supplied PDF is a scan without a text
layer. Page references below are **pages of the scanned PDF**; the printed page numbers
are roughly ten lower. Key passages were checked directly against the scan; the chapter
structure follows the book's contents page.

## 1. What the method studies

Controversy mapping studies **sociotechnical controversies**: debates that relate to
science and technology and that take place in public rather than behind closed doors
(p. 23). The object is not argument in general. It is argument that is technical *and*
public, and therefore leaves records that can be followed.

The method is older than its digital tools. Its home is Science and Technology Studies
(STS), Actor–Network Theory (ANT) and the study of scientific controversies. Digital
methods extend its reach, but do not replace its core discipline: follow actors, trace
associations, and keep the map answerable to the records that produced it.

## 2. Epistemic stance: neither realism nor relativism

The book rejects two positions that both make controversies look unimportant:

- **Philosophical realism** assumes that truth is “out there” and that controversy is
  merely the residue of incomplete knowledge; once the facts are known, the dispute
  should dissolve.
- **Relativism** assumes that truth is only what is accepted at a given time; if all
  truths are alike, there is no reason to take an opponent's argument seriously.

Controversy mapping instead starts from **co-production**: truth and power are built
together, and solutions to the problem of knowledge are embedded in practical solutions
to the problem of social order (p. 26, drawing on Shapin and Schaffer and Jasanoff).
The map is therefore not a neutral view from nowhere. It is an intervention that makes
some actors, claims and relations more visible than others. The honest response is to
declare that position, not to pretend it does not exist.

## 3. The cartographer's creed

The book's most compact statement of method is the seven-rule “cartographer's creed”
(pp. 26–27):

| Rule | What it requires | What it forbids |
| --- | --- | --- |
| **Follow the actors** | Learn from participants what belongs to the controversy and what matters. | Presuming that the analyst already knows the real issue, the important actors or the correct side. |
| **Provide weighting** | Give visibility in proportion to the difference an actor makes in the debate. | Presenting every viewpoint as equally prominent, or reducing the map to a popularity ranking. |
| **State your position** | Declare how the analyst's stance shapes the map and its intervention. | Pretending to be disinterested. |
| **Stay with the trouble** | Keep the complexity that the controversy actually has. | Using theory or method as a shortcut that flees the mess. |
| **Follow the medium** | Use the records the medium itself produces, and study the infrastructures that produce them. | Treating a platform export as a transparent window onto public opinion. |
| **Draw legible maps** | Simplify only to aid navigation, cautiously, transparently and reversibly. | Making a simplification that cannot be walked back to the underlying records. |
| **Open the inquiry** | Publish data, code and text where possible; invite affected people to participate. | Keeping the map as a closed analyst-only artefact. |

The creed is not decoration. Each rule corresponds to a failure mode that an automated
pipeline can reproduce at scale: invented actors, false balance, hidden normativity,
premature closure, platform realism, irreversible diagrams and extractive research.

## 4. Three movements

The book organizes the work as three movements (pp. 28–33):

1. **From knowledge claims to debates.** A claim becomes controversial when another
   actor contradicts it and the contradiction matters to a public. The unit is not a
   single statement but a *line of dispute*: claim, counter-claim, and the issue that
   holds them together.
2. **From actors to networks.** Follow the associations between actors: citations,
   links, replies, quotes, mentions, funding, membership, co-authorship, shared
   devices, inscriptions and infrastructures. The network is a way of holding those
   associations accountable, not a picture of the controversy itself.
3. **From networks to worldviews.** Networks flatten the landscape. They can show who
   is connected to whom, but they hide how larger socio-political oppositions are
   **telescoped** into smaller technical details (p. 33). The final interpretive move
   asks what competing “cosmologies” or worlds are at stake in the apparently technical
   disagreement.

This third movement is essential for LaclauGPT. A network of mentions is not yet an
account of what the fight is about; the map must return to the substantive opposition
that organizes the technical detail.

## 5. Workflow

### 5.1 Bound the controversy

A map needs a boundary. The book is explicit that most controversies have no natural
edge, and that **where to stop is always partly a subjective and political decision**
(p. 63, quoting Law and Ruppert). Boundaries can be spatial (a jurisdiction or site),
communal (the affected communities), temporal (a dispute's active period), or medial
(the platforms and genres included).

For LaclauGPT, the boundary must be a researcher decision recorded before analysis:
issue/question, period, venues/platforms, languages, actor inclusion rules and the
reason for exclusion. It is not a model decision and must not be silently widened to
make the graph look fuller.

### 5.2 Follow the medium and collect records

Chapter 6 distinguishes **querying**, **scraping**, **crawling** and **curating** digital
records. The point is not to harvest the largest possible corpus. It is to obtain the
records that the medium actually produces and that let associations be reconstructed:
links, replies, quotes, mentions, page histories, search results, platform metadata and
the affordances that shape them.

The mapper also studies the **infrastructure** of the medium: what is public, what is
recommended, what is deleted, what is ranked, what is invisible. A platform export is a
sample shaped by an interface, not a neutral census.

### 5.3 Build an actor–issue table before a network

The book's examples begin with an inventory of issues and actors, not with a graph. A
useful working table records:

- the issue or disputed question;
- the actor making a claim (human, collective, institution, device, document or other
  non-human actant);
- the claim or position in the actor's own terms;
- the evidence: source, date, span or locator;
- the relation to another actor or issue, and the evidence for that relation;
- the actor's weight in the dispute and the evidence for that weight.

The table makes the later network auditable. A graph drawn without it is usually an
aesthetic object with no chain of reference.

### 5.4 Analyse relations, not just clusters

Chapter 7 covers visual network analysis: structural holes, clusters, centres, bridges,
node ranking and node typology. These are exploratory devices. The book warns that
**networks are not actor-networks**: a cluster in a co-mention graph is not automatically
a collective actor, and centrality is not automatically importance in the controversy.

For each edge, retain direction, date, origin and the evidence that supports it. A
repost, a quotation, a reply and an endorsement are different relations and should not
be collapsed into one undifferentiated “connection”. Missing links stay visible as
missing; they are not filled by inference.

### 5.5 Move to worldviews and narrative

A controversy atlas is more than a graph. It combines issues, actor/issue positions,
axes of dispute, alliances and oppositions, and a **storyline**. A good storyline is
(p. 235):

1. unified — it has one argument, even if it contains twists;
2. clear — it can be put in one or two paragraphs;
3. specific — it stays close to the nuts and bolts of the controversy;
4. instructive — it generalizes to other collective phenomena;
5. politically honest — it declares the intervention it hopes to produce.

The simplification must be **reversible** through a **chain of reference** from the
storyline back to the observations, the analysis and the protocol (p. 236). The book
compares this to the paratext of a scientific paper: footnotes, tables, appendices and
data availability exist so a reader can rewind the simplification. Digital media can
lower the cost of publishing that chain, but they do not remove the interpretive work.

### 5.6 Declare the intervention

Mapping is a form of intervention (chapter 9). The mapper is not outside the controversy
looking in; the map changes visibility, can strengthen some actors and weaken others, and
can become a resource in the dispute. The minimum honest output is a statement of:

- whose visibility the map raises or lowers;
- what the map is intended to help a reader do;
- what the map cannot settle;
- which actors or records were excluded, and what that exclusion may hide.

## 6. Choosing a controversy and knowing when to stop

The book offers four feasibility criteria (Figure 9, p. 56; discussion pp. 56–57).
Mapping is more useful when:

| Criterion | More mappable | Less mappable |
| --- | --- | --- |
| **Positions** | multiple, overlapping, no single dominant framing | binary and heavily unbalanced |
| **Temperature** | hot: live, public, producing records | cold: settled or invisible |
| **Expertise** | specialized enough that a map adds navigation | commonplace enough that the map repeats common sense |
| **Records** | accessible and rich enough to follow associations | secret or too thin to reconstruct relations |

A binary controversy with a tiny skeptical minority is a warning, not an invitation:
giving it visibility can become a form of complicity with the actor keeping it alive.
“Truly binary controversies are not really in need of mapping” (p. 57).

The book also describes a **hype cycle** of controversy mapping: initial optimism, a
long plateau of disillusionment, and eventually a satisfactory map (Figure 10, p. 63).
The plateau is where the analyst confronts the stopping problem. There is no technical
solution to “where to stop”; there is only a defensible boundary, declared in advance and
revised transparently if the evidence requires it.

## 7. What counts as evidence

- **Actors are not only humans.** ANT includes non-human actants — documents, maps,
  devices, infrastructure, animals, software — when they make a difference to the course
  of action. The map should record what an actant does, not attribute intentions to it.
- **Associations are relational evidence.** A claim that two actors are allied needs a
  trace: a citation, a link, a shared statement, a joint action, a reply. Co-occurrence
  in a sample is not by itself an association.
- **Weighting needs evidence.** Visibility should be proportional to the difference an
  actor makes; the evidence can be frequency, response, centrality in a documented
  relation, or explicit attribution by other actors. A raw mention count is a weak proxy
  and should be labelled as such.
- **Symmetry is a check, not a slogan.** Follow both promoters and critics, including
  debunkers. The book's example of a fake-news story spreading through its debunkers
  shows why symmetrical tracing changes the map.
- **Uncertainty and absence are data.** Leave missing links, unresolved positions and
  unmapped actors visible. Do not force every actor into a camp or every claim into a
  binary.

## 8. Planned LaclauGPT adaptation

This is a **Stage 3 optional strategy**, not a replacement for Stage 1 multimodal social
semiotics or Stage 2 Laclau–Mouffe discourse theory. It should be attempted only after
those stages are complete for the bounded case, and it must remain independently
reviewable.

### Inputs

1. A researcher-defined controversy boundary: issue, period, venues/platforms,
   languages, actor-inclusion rules and exclusions (p. 63).
2. Stage 1 records for the sources inside the boundary: source text, images, video,
   timestamps and provenance.
3. Stage 2 readings, attributed to the analyst/agent that produced them, where the
   material supports articulation, equivalence, difference or frontier claims.
4. A **relation table** for the bounded corpus: who links to, cites, quotes, replies to
   or mentions whom, with source, target, relation type, date and evidence locator.
   This is the decisive input. Without it, an LLM can write a plausible essay with
   arrows but cannot satisfy the creed's weighting or chain-of-reference rules.

### Outputs

- a controversy atlas specification: issues, actor/issue table, positions, axes of
  dispute, alliances/oppositions, each edge with evidence;
- a storyline with the five characteristics above;
- a chain of reference from every map claim to source IDs and locators;
- an explicit `unmapped`/`excluded` list: actors, sources and disputes left out, and
  what the exclusion may hide;
- a declared intervention: whose visibility the map raises or lowers, and what it is
  for;
- a separate, attributed Stage 2 reading where the map touches Laclauian concepts. The
  two readings must not be blended into one voice.

### Scope

Use **one to three bounded case studies**, not a corpus-wide pass. The method's value is
in the depth of the reconstruction, and its cost is in curation, relational data and
review. A thousand-post “map” produced without a relation table is the failure mode the
book warns against.

### Review gates

A controversy map should not advance unless a reviewer can:

1. reconstruct at least one association from the original record, not only from the
   model's summary;
2. identify a missing perspective or a link the map does not claim;
3. explain how the boundary was chosen and what it excludes;
4. trace the storyline back through the chain of reference to source IDs;
5. distinguish a Stage 2 interpretation from a Stage 1 observation and from the map's
   own relational claim;
6. say what intervention the map makes and why that is defensible.

## 9. Relationship to Laclau–Mouffe and Discourse Network Analysis

Controversy mapping is **not** Laclau and Mouffe, and it should not be prompted with
their vocabulary. It has a different ontology (ANT), a different unit (associations
between actants) and a different test (can the map be reversed into its records?).

The traditions can nevertheless be read together:

- Laclau and Mouffe ask **by what logic** a division is constituted: articulation,
  equivalence, difference, nodal points, frontier, antagonism.
- Controversy mapping asks **which actors** perform a division, with what allies,
  devices and inscriptions, through what public records.

Read together, they are complementary questions. Produced independently, a controversy
map can serve as a check on a Stage 2 reading; produced from Stage 2 categories, it
becomes a tautology with a network diagram attached. The disagreement between the two
readings is itself a finding.

Discourse Network Analysis (Leifeld) is a third, statement-based strategy. Its unit is
the attributed actor–concept–stance statement; controversy mapping's unit is the
association between actors and issues. The two graphs should stay distinguishable by
their units and edge meanings, even when they use the same bounded corpus.

## 10. Anti-patterns

- **The essay with arrows.** An LLM invents plausible relations and a diagram; no edge
  can be traced to a record. Violates follow-the-actors, weighting and reversibility.
- **The binary camp map.** Two camps are drawn because they are easy to draw; the
  multiple positions and overlaps that make the controversy worth mapping disappear.
- **The popularity ranking.** Raw mention counts are presented as importance without
  evidence of the difference an actor makes.
- **Platform realism.** A platform export is treated as public opinion rather than a
  shaped sample produced by an interface and a business model.
- **Borrowed Laclau vocabulary.** The map is described with “nodal point”, “empty
  signifier” or “frontier” before Stage 2 has established those readings.
- **Irreversible simplification.** A beautiful map or storyline cannot be walked back to
  the data, the protocol and the excluded material.
- **Extraction without return.** The inquiry is not opened to the people with stakes,
  and the map's intervention is not declared.

## 11. References

Venturini, T. and Munk, A. K. (2022). *Controversy Mapping: A Field Guide*. Cambridge:
Polity Press.

Works the book relies on and that a full implementation should cite directly rather than
only through the field guide:

- Latour, B. (2005). *Reassembling the Social: An Introduction to Actor–Network-Theory*.
  Oxford University Press.
- Law, J. and Ruppert, E. (2013). “The social life of methods: Devices for
  re-description.” *Journal of Cultural Economy*.
- Rogers, R. (2013). *Digital Methods*. MIT Press.
- Shapin, S. and Schaffer, S. (1985). *Leviathan and the Air-Pump*.
- Jasanoff, S. (2004). “The idiom of co-production.” In *States of Knowledge*.
- Leifeld, P. (2017). “Discourse Network Analysis: Policy debates as dynamic networks.”
  In *The Oxford Handbook of Political Networks*.

## 12. Open decisions before implementation

- Which bounded AI26/FI27 case is substantive enough to justify the curation cost?
- Can Collection supply a relation table (links, replies, quotes, mentions) with dates
  and provenance, or only per-post records?
- What is the minimum relational evidence for an edge, and who reviews ambiguous edges?
- How will the map's `unmapped` list and intervention statement be stored and reviewed?
- Should the first pilot be manual (researcher-built atlas) before any automated
  extraction, following the book's own warning about the plateau of disillusionment?

These are researcher decisions. No code should be written until they are settled.
