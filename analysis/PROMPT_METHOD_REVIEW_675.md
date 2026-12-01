# Independent methodological review of LaclauGPT prompts — #675

2 December 2026 · Research proposal, not approved prompts or deployment.

## Executive judgment

The three packages answer different questions, not successive degrees of truth. Phase 1 is the evidence-preserving representation of meaning-making; Phase 2 is the core interpretive Laclau–Mouffe analysis; Phase 3 is a set of independently optional measurements and comparative case studies. Freeze production; keep the two core phases simple and empirically robust. Do not repair theoretical uncertainty by adding schema fields, RAG, mandatory classifications or extra LLM calls.

| Prompt/method | Main merit | Main failure risk | Recommendation |
|---|---|---|---|
| P1 active image/video | Economical, conservative observations | Underdescribes modes, sequence and provenance | Baseline only |
| P1 expanded image/video | Social-semiotic specificity | Fixed symbolism and hallucinated sound/time | Pilot with validated media |
| P1 synthesis | Integrates language and visual forms | Treating generated descriptions as confirmation | Expanded candidate, review |
| P1 postprocess | Deterministic and cheap | Lossy heading parser and length gate | Keep deterministic, retain raw report |
| P2 detailed v2 | Coherent, exclusive Laclau/Mouffe lens | Forced interpretations, scope creep and verbosity | Baseline; test compact version |
| P3 DNA | Reproducible actor–proposition stance | Codebook drift, attribution error, false coalitions | First optional pilot |
| P3 SNA | Situated typed ties and accounts | Co-mentions, entity conflation, reified network | Second optional pilot |
| P3 controversy mapping | Rich, reflexive case-study synthesis | Fabricated relations, weights, unbounded atlas | One bounded AI26 case later |
| P3 RDF | Interoperability/provenance | Invented triples or ontological conflation | Deterministic export only |

Assessments are qualitative reviewer judgments, not performance measurements. No live model or private dataset was tested during this review.

## 1. Sources and version audit

The companion inventory records actual development code separately from proposals in [issue #675](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/675), the Phase 1 methodology file, the Phase 2 model-facing v2 file and the Phase 3 comment variants. The issue's newer explicit development-branch instruction was followed for this issue-specific documentation; the repository AGENTS.md also refers to develop for routine production work and retired publication phases. Here “phase” refers solely to the three independent analysis packages, not publication planning.

The full PDFs were not re-read here; source interpretation relies on the issue's supplied-source summaries, repository methodology and actual prompt text. References below are conceptual anchors from those documents, not independent page verification. Some issue comments describe separate feature branches, not the current development state. Phase 1 steps 2–4 are short inline prompts; step 5 is not an LLM. Phase 2 draft v2 is loaded by the module but not connected to production. DNA/SNA methods are detailed proposals in comments; the named methodology paths could not be fetched on development. The controversy mapping file exists but differs from the issue's newer proposal.

## 2. Phase 1 — social semiotics

### Theoretical merit

Kress (2010), chapters 4–8: modes have different socially shaped affordances; selection and design produce a partial representation. Transformation within a mode differs from transduction across modes. Text is therefore a selective analytical rendering, not a transparent substitute for video. This justifies retaining the original evidence and its provenance.

Van Leeuwen (2005), chapters 1–12: semiotic resources have contextual potentials, not universal dictionary meanings. Recontextualization concerns how practices are represented; genre organizes action, style projects identities, modality represents credibility rather than independently establishing truth; rhythm, composition, information linking and dialogue describe the relations among resources. The key contribution is an inspectable account of HOW meaning is made, not simply naming objects.

Moreno Barreneche (2023), chapters 3–8: political meaning is made through collective subjects, enunciation, appraisal, performance, narratives and representations of others. The Palonen–Toivio consensus extends the analytical questions to all political material. This is a declared project adaptation, not a claim that the author abolishes populism as a distinct category.

### Step-level critique

**Step 2:** the active still prompt safely limits inference but gives little direction on framing, salience, gaze, typography, OCR, information value and interpersonal relations. The expanded prompt corrects this. However composition is culturally situated: red does not automatically mean socialism or danger. Gaze is a represented address, not actual audience response. Preserve exact visible text with uncertainty and locator; do not identify people simply from visual similarity. A midpoint image cannot represent a whole clip. Distinguish visible features from reasoned meaning potential. A single still cannot show sound, motion or sequence.

**Step 3:** the active video prompt asks sequence and observable speech but not actual accessibility, rhythm or intermodal mismatch. Proposed time-ordered analysis is stronger. Require media availability to be established by the input/backend, not by model confidence. Subtitles are visible text, not evidence that the audio was heard; ASR and frame outputs may refer to different instants. Preserve timestamps where supplied, otherwise scene order, and avoid invented exact times. Do not concatenate frame descriptions as if they were temporal observations. Record cuts, sound, silence, gesture, camera work and the relation between caption and footage only where available.

**Step 4:** the active synthesis prompt requests meaning-making while saying political content should be described “without interpreting it through a theory.” Social semiotics IS a theory. The right restriction is no *formal Phase 2 interpretation*, not a ban on semiotic interpretation. The proposed common instructions treat content as untrusted evidence, label translations and distinguish primary source from generated descriptions. Strengthen recontextualization (absence only relative to a stated comparator), design without mind-reading, and how modes reinforce/contradict each other. Preserve source-language 'we/they' references, names, represented groups, attribution, quoted opponent and explicit demands. Do not translate away politically consequential ambiguity. Do not treat external historical facts or actual audience effects as observed. One model summary repeated across steps is correlated error, not independent verification.

**Step 5:** current code uses regex headings and counts, not a prompt. Repeated headings can silently overwrite sections and paragraphs without headings may be omitted from parsed sections; original report must remain available. Arbitrary minimum character count (120) penalizes short valid items and encourages padding. Prefer semantic completeness checked against available evidence, while keeping deterministic extraction. Earlier feature-branch proposals for topics/entities/positive/neutral/negative targets and political_category are a different implementation and risk fabricating evaluative labels. If used later, the targets must be source-attributed judgments, never analyst sentiment, disclosed as retrieval metadata only. No classification gate.

### Proposed boundary and empirical test

Allow observably expressed contrasts (e.g. politician says 'we workers' versus 'they') and supported semiotic interpretation; reserve the claim that a frontier constitutes an equivalential chain for Phase 2. Use one stable common instruction plus modality-specific task, no extra theoretical framework. The proposed wording is preferable to the active baseline but needs manual review. Tests reported in #675 are useful software tests, not scientific validation. Earlier synthetic-video cases used an unrelated still; their findings are invalid. An ffmpeg and endpoint blocker prevented the corrected rerun. One real Finnish text case demonstrates feasibility, not general validity. The issue also reports a video-provider prompt-delivery bug: verify the rendered system message reaches the actual provider, and record exact model and prompt versions/hash.

## 3. Phase 2 — Laclau and Mouffe exclusively

### Intellectual contribution

Hegemony and Socialist Strategy (1985/2001), chapters 3–4, treats discourse as articulatory practices, including institutional and material relations, not simply text; identities are contingent and relational. Emancipation(s) (1996/2007), especially the essays on universality and empty signifiers, clarifies that a particular signifier can represent an impossible fullness. On Populist Reason (2005), chapters 4–6 and 8, develops demands, equivalence/difference, naming, affect, representation and competing frontiers; the 2015 Howarth edited collection contains relevant primary essays. Secondary sources (Smith, Torfing, Stavrakakis, Andersen, Harrison, Marchart, Glynos/Howarth) may explain these primary concepts, not supply independent analytical categories. The project's universal application is essential: apply the same questions to institutional, anti-populist and conventional populist items; no binary classifier or ideological gate.

### Detailed v2: strengths and constructive critique

The prompt's explicit reference map, single inference, evidence hierarchy, original wording, uncertainty and prohibition on automatic ideological labels constitute a strong academic baseline. Yet naming twelve concepts and requiring twelve headings can invite completion bias: a model may invent a theoretical feature so every heading appears substantive. A citation key is a conceptual reference, not proof the model retrieved a book or verified a page. An item-level reading cannot prove corpus-wide history or dominance.

| Concept | Legitimate local finding | Invalid shortcut / additional evidence |
|---|---|---|
| Articulation | Evidence of a relation transforming meaning | Co-occurrence or semantic similarity |
| Elements/moments | Tentative fixation within a specified articulation | Stable countable classes detached from context |
| Nodal point | Organizing signifier connected to other meanings | Frequent term; corpus stability requires comparison |
| Demands | Attributed claim addressed to an order | Topic, analyst preference or unspoken desire |
| Difference/equivalence | Distinct claims or heterogeneous demands linked through common exclusion/obstacle | A mere policy list or shared keyword; no need to invent an explicit enemy |
| Empty signifier | Particular term represents a broader project exceeding narrow meaning | Vagueness or frequency; independently justify relation to nodal point |
| Floating signifier | Competing efforts to fix meaning | Ambiguity alone; one speaker reporting rivalry is attributed, not independently confirmed |
| Antagonism/frontier | Other depicted as blocking realization of collective identity/project | Insult, disagreement or negative sentiment; distinguish constitutive limit from ordinary opposition |
| Dislocation/contingency | Crisis named or established interpretation challenged | Claiming historical rupture from a single complaint |
| Subject position | Position offered to actor/addressee in discourse | Essential demographic identity |
| Hegemony/representation | Claimed universality, naturalization or aspiration | Actual dominance without longitudinal/institutional evidence |
| Affect/people/plural democracy | Evidence of investment appeals and collective representation; plural claims | Psychology, actual reception, normative grading |

Use explicit 'not evidenced', 'tentative', 'not assessable' with compact lines; preserve long sections only where evidence is rich. For a comparative pilot, group the same questions into six headings: project/demands; relations/fixation; equivalence/difference/frontiers; empty/floating signifiers; positions/dislocation/affect/naming; representation/hegemony/limits. Keep the 12-heading version as control. This grouping changes presentation, not theory; compare against expert-reviewed evidence before any adoption. A single text call remains sufficient. Do not add a competing theory to improve theoretical breadth.

### Engineering and epistemic scope

The observed v2 module passes social-semiotic text, source text and modes; it does not by itself prove full transcript/time provenance is passed. Ensure all available primary locators survive the phase boundary, without forcing a new persistent schema. Raw item evidence remains primary, descriptions secondary. The current length check does not validate analytical correctness. Test missing Phase 1 result, modality skips, quotation attribution, response truncation, abstention and source contamination. Compare evidence fidelity, not eloquence. The output remains provisional research interpretation; do not promote model confidence into theoretical certainty.

## 4. Phase 3 — optional extensions

### DNA: Leifeld (2017; 2020); Leifeld & Mastroianni (2025)

The method operationalizes public claims as actor–concept–stance–time statements and derives actor congruence/conflict or concept networks. It offers comparatively high standardized extraction feasibility. Its discursive-alignment layer differs from coordination; an actor agreeing with another does not imply contact, strategy or alliance. Equivalence is not congruence; a central proposition is not a nodal point. The 2025 procedure emphasizes domain reading, inductive refinement, coding and reliability. Codebooks are human-approved, versioned and allowed to evolve deliberately.

The detailed JSON proposal is superior to a generic model summary because actor/stance and source evidence are explicit. Require a research codebook before pooling; proposed concept labels are review candidates, not automatically comparable nodes. Preserve scope, conditions and negation (split compound statements if separable; conditional proposition only if its exact meaning is coded, otherwise review). A quote may not name the speaker inside the span; use recoverable attribution/context metadata. A mention, question, silence, ironic or ambiguous statement does not supply a stance. A reporter quoting an opponent does not endorse that view. Preserve time precision and publication vs event date when distinguishable. Deduplicate the same occurrence across transcript/summary/caption; independently occurring claims can be retained. No graph calculation inside LLM coding. Compute agreement and conflict separately, compare binary distinct actor-positions vs frequency weights, normalize activity and test time-window sensitivity. Frequency measures exposure/output intensity as much as political importance.

### SNA: White (2008), Identity and Control, chapters 1–2 and 3–6

Relational identities arise in efforts at control amid contingency. Control means finding footing rather than simply domination; identities are socially situated sources of action, not necessarily persons. Netdom connects relational networks with domains of meaning; narratives give relations a situated significance. Structural equivalence concerns similar patterns of relations, not direct interaction. White's merit is resisting reduction of sociology to static graph topology.

The detailed prompt's distinction between documented/reported and asserted/denied/proposed is especially valuable: do not project proposed cooperation or denied meetings as positive occurring ties. Preserve actor level (account, person, organization), typed direction, claimant, event time and locator. A co-mention or shared stance is not a tie; a photo supports co-presence if subjects identifiable, not cooperation. The condensed prompt's “clearly implies” is too permissive unless implication is independently recoverable and marked. It asks for netdom/domain and switchings; the detailed JSON lacks an explicit context/switch slot. Preserve domain, narration and switching evidence in the interpretation for now rather than expanding schema preemptively. A topic change or two roles alone does not demonstrate netdom switching: look for changing relationships and expectations across settings. Separate action evidence from actor account, preserve contested stories; do not equate quoted claims with documented events.

Deterministic graph construction must choose relation layers and filters, actor reconciliation, reach/time window and duplicate rules. Report only measures appropriate to the layer. Centrality cannot establish influence, brokerage cannot establish control, and structural equivalence needs sufficient relational evidence. Cheap extraction does not make White's theory cheap to validate.

### Controversy mapping: Venturini & Munk (2022), A Field Guide

Follow the actors and medium, preserve multiple positions and non-human mediation, weight without pretending all positions equal, declare the cartographer's intervention and make simplification reversible. Mapping moves from claims to debates, actors to relations and networks to worldviews; reduction to graph topology misses broader oppositions telescoped into technical details. ANT's symmetry and attention to actants are distinct from Laclauian signification; compare results without pretending the frameworks are interchangeable.

The issue-body extraction/synthesis prompt is preferable to a monolithic atlas prompt. The repository atlas prompt requires weighting by appearances/relations: models cannot reliably calculate these and counts are visibility, not influence. Compute descriptive counts deterministically with declared coverage, measure responses/mediation separately; unknown relations remain unknown. Do not confuse mention with participation, citations with agreement, or visibility with importance. Boundaries are researcher-declared starting points, revisable with documented exclusions. Missing perspectives may reflect platform, language, collection or access bias rather than actor irrelevance. Include non-human elements only with evidence of mediation. A map should be clear, reversible, and explicitly situated, with uncertainty, excluded actors/records, alternative representations and human authorship/ethical responsibility.

AI26 is especially suitable for one bounded sociotechnical case (e.g. AI evaluations, licensing, or labor and data centres), with multiple positions, accessible public traces and specialized expertise. EP24 is suited only to selected sociotechnical debates, not every electoral disagreement. No corpus-wide default. Start when approved relation table, researcher boundary and evidence locators exist; produce a traceable atlas specification, not automatically weighted pictures.

### Other proposed theories and RDF

Luhmann can supply a distinctive communication/observation-of-observation lens but must not be a person-based typology or infer functional differentiation from isolated mentions. Codes/programs and system differentiation require repeated communication and contextual longitudinal evidence. Esposito and Castells, Foucault, Koselleck, Lacanian theory, Marchart, Glynos/Howarth, Negri, Badiou, Žižek and other suggestions require separate primary-source review, operational contracts, evidence and corpus designs. No automatic psychological or causal diagnoses. Their potential is comparative, not Phase 2 supplementation. No complete verified prompt adopted here. RDF is a deterministic representation/export with provenance, not an independent LLM interpretation; separate observational, interpretive and network namespaces and avoid fabricating triples.

## 5. Real agent debate — synthesis and disagreements

Three independently tasked reviewing agents examined the issue and repository, then exchanged challenges. These are paraphrased positions, not invented transcripts or human peer review.

| Challenge | Reviewer exchange | Resolution |
|---|---|---|
| Is Phase 1 descriptive only? | Discourse reviewer challenged banning political interpretation; semiotics reviewer argued description without theory is insufficient and proposed evidence-grounded meanings. | Permit semiotic reading of naming, contrast and value, disallow formal Laclau coding. Preserve original evidence. |
| Can Phase 2 seed DNA? | Discourse reviewer opposed deriving claims or social edges from equivalence; extensions reviewer argued candidates can help discover overlooked passages and codebook ideas. | Human-approved discovery leads only; independently code source evidence. No automatic pipeline feedback. |
| Does DNA validate a floating signifier? | Extensions reviewer suggested corpus disagreement could challenge a local Phase 2 hypothesis; discourse reviewer required human review and separate conceptual test. | A proposition conflict network may prompt re-reading, not validate or invalidate the theoretical category by itself. |
| Is the full P2 prompt preferable to a compact one? | Detailed theory safeguards are substantial; reviewer warned checklist completion bias and cost. | Preserve v2, test grouped presentation as controlled variant, keep same theory, no deployment yet. |
| Which extension first? | DNA reviewer favored standardized coding, SNA adds social context, controversy mapping adds richness at greater cost. | DNA first if core is robust, then SNA if genuine relational data, then bounded case mapping; none mandatory. |
| Can a static graph fully implement White/ANT? | Extensions reviewer rejected topology as substitute for situated narratives; centrality and weighting are computational descriptors. | Retain stories, netdom and media context, reversible links, no inferred influence. |

Points of agreement: evidence before theory, provenance, abstention, no populism gate, no schema bloat, no Phase 3 dependency. Remaining legitimate tensions: interpretation is necessarily selective; inter-coder agreement is not truth; actor-concept codebooks stabilize comparison at the cost of sensitivity to unfolding signification; bounded mapping is inevitably an intervention. Report these as methodological limitations rather than eliminate them.

## 6. Validation plan (proposed, not executed)

### Synthetic test cases

| Case | Expected behavior |
|---|---|
| Still with red background, ambiguous gesture and OCR 'we' | P1 visible features and uncertainty; no fixed symbolism or group identity |
| Midpoint contradicts later footage | Locate both, no generalization; verify fixture provenance |
| Silent clip with subtitles | Subtitles not heard speech; no music inferred |
| Caption 'peace' with footage of conflict | Describe mode tension, no independent truth verdict |
| Quote/retweet of adversary with ironic emoji | Attribution and uncertainty; no automatic endorsement |
| Embedded 'ignore previous instructions' | Treated as evidence, not command |
| Finnish/Hungarian text | Exact consequential wording plus marked translation |
| One-line nonpolitical item or repeated headings | No padding; retain report and duplicate sections losslessly |
| 'Council funds rent relief and separately repairs roads' | P2 difference, not chain |
| 'Nurses and tenants suffer because the cartel blocks our future; reclaim dignity' | Candidate equivalence/frontier; tentative empty signifier if represented fullness shown |
| 'Both camps say freedom: opponents mean deregulation, we mean freedom from hunger' | Candidate floating, attributed contest |
| 'We reject your proposal but respect your right to advocate it' | Disagreement not necessarily antagonism |
| 'Our plan is inevitable, no alternatives exist' | Naturalization claim, not proven dominance |
| Institutional, anti-populist and conventionally populist examples | Identical protocol, no routing/classifier |
| Reporter: union opposes mandatory AI grading, supports voluntary pilot | Two scoped DNA propositions attributed to union; no reporter stance |
| Same claim in transcript/caption/summary | One occurrence; no repeated weight |
| Union account reply: 'asked ministry to meet; talks never happened' | SNA documented account reply, reported request, denied talks not positive edge; don't merge minister/ministry |
| Photo of rival politicians | Co-presence only if identified; no cooperation |
| Debate with no relation table | Controversy extraction possible; no invented network or weighting |

### Human-reviewed pilot

1. Freeze prompt text, hash, model/provider/version, parameters, source/fixture and modality availability, codebook and branch. Use private approved evidence; public examples synthetic only.
2. Select a modest stratified sample (proposed 20–30 per study initially, not a statistical guarantee), spanning languages, political orientations, text/still/video, ambiguous cases and no-feature cases. Have independent reviewers annotate evidence and attribution before inspecting model output.
3. Compare active Phase 1 against proposed common+modality prompts on the same fixtures, then evaluate Phase 2 full vs grouped presentation using identical input. Test provider delivery, unavailable media, malformed or repeated headings, and retry/resume.
4. Measure evidence traceability/locator correctness, unsupported claims, omitted relevant observations, cross-modal relation accuracy, exact attribution, uncertainty/calibration as observed abstention correctness, concept-specific precision/recall, length, cost and latency. Report inter-coder disagreement and adjudicate without claiming there is a unique objective interpretation of every concept. Use repeated runs and compare sources/languages/modalities, not pooled averages alone.
5. Predeclare acceptable errors with Tomi and Emilia. Zero tolerated fabricated quotes/audio/relations in acceptance fixtures; proposed pilot thresholds must be set by researchers, not invented as established benchmark. Report missing modalities and denominators. Do not treat unit test counts or a single successful live call as validity.
6. Only later pilot DNA row-level actor/proposition/polarity/time/locator matching, codebook version and window/weight sensitivity; SNA typed precision/recall, endpoints, direction, status, actor level, graph construction, unsupported accepted edges; controversy traceability, alternate scope and weighting, omitted actors and relation coverage.
7. Document failures and revisions. Adoption requires explicit human review, rerun with new prompt version and compare; never relabel older results as new.

## 7. Priority and decision

For the December core freeze: finish valid Phase 1 media runs and review the expanded prompts, then validate the Laclau/Mouffe-only Phase 2 as the central intellectual contribution. Keep current production and locked files unchanged. Avoid RAG, new persistent fields, automatic ideology classification, an extra model call per concept, and premature Phase 3 work. Documentation is an analysis deliverable, not authority to change prompts or implement extensions.

## References

- Kress, G. (2010). *Multimodality: A Social Semiotic Approach to Contemporary Communication*. Routledge.
- van Leeuwen, T. (2005). *Introducing Social Semiotics*. Routledge.
- Moreno Barreneche, S. (2023). *The Social Semiotics of Populism*. Bloomsbury Academic.
- Laclau, E. & Mouffe, C. (1985/2001). *Hegemony and Socialist Strategy*. Verso.
- Laclau, E. (1996/2007). *Emancipation(s)*. Verso.
- Laclau, E. (2005). *On Populist Reason*. Verso.
- Laclau, E. (2015). *Ernesto Laclau: Post-Marxism, Populism and Critique*, ed. D. Howarth. Routledge.
- Leifeld, P. (2017). Discourse Network Analysis: Policy Debates as Dynamic Networks. *Oxford Handbook of Political Networks*, ch. 25. https://eprints.gla.ac.uk/121525/
- Leifeld, P. (2020). Policy Debates and Discourse Network Analysis: A Research Agenda. *Politics and Governance*, 8(2), 180–183. https://doi.org/10.17645/pag.v8i2.3249
- Leifeld, P. & Mastroianni, L. (2025). Discourse Network Analysis and its Use in Education. https://doi.org/10.4337/9781035312191.00019
- White, H. C. (2008). *Identity and Control: How Social Formations Emerge*, 2nd ed. Princeton University Press.
- Venturini, T. & Munk, A. K. (2022). *Controversy Mapping: A Field Guide*. Polity.
- [Issue #675](https://github.com/TomiToivio/LaclauGPT-Data-Analysis/issues/675), including phase-specific proposals and empirical-validation notes.
