# AI26 public codebook — ideological contestation over AI

This is the publication-safe reference codebook for the AI26 study described in
`TomiToivio/LaclauGPT/LaclauGPT_Ideological_Contestation_Over_AI.md`. It is public methodology, not a dump of
private corpus-derived labels or researcher annotations.

The codebook is intentionally **non-adjudicative**. It supplies candidate
vocabulary and conceptual anchors to context memory and prompts. Codebook terms
are never source evidence, and matching a seed does not establish a theoretical
role or ideological formation.

## Canonical formations (kind=formation)

The current computational vocabulary is deliberately small so aggregation and
visualization remain stable. Storage and filtering use normalized snake_case IDs; older
paper/codebook wording remains retrieval vocabulary rather than canonical storage labels:

- `existential_risk`
- `accelerationist`
- `left_accelerationist`
- `ai_safety`
- `critical_ai`
- `anti_ai`
- `other`
- `unknown`

Definition attached to each seed:

> Canonical AI26 computational formation label used as a PROVISIONAL sensitising
> category. Membership must be supported by source evidence; multi-label overlap,
> uncertainty and abstention are valid. These labels are reproducibility anchors,
> not a closed ontology and not permanent properties of actors.

Normalization aliases:
- `doomerism`, `AI doomerism`, `x-risk` -> `existential_risk`
- `accelerationism`, `e/acc`, `techno-optimism` -> `accelerationist`
- `left-wing accelerationism`, `left techno-optimism` -> `left_accelerationist`
- `AI safety`, `alignment discourse` -> `ai_safety`
- `AI Critical`, `Critical AI` -> `critical_ai`
- `anti-ai`, `pause_ai`, `anti_ai_protest` -> `anti_ai`

The paper's research vocabulary is richer than these six aggregation labels.
Techno-optimism, e/acc, singularitarianism, transhumanism, existential-risk
reasoning, alignment, Critical AI Studies, labour resistance, artist/creator
opposition, environmental resistance and opposition to particular deployments
must not be collapsed automatically into one formation without evidence.

## Formation label collapse decision (#454; 2026-11-22)

The six canonical formation IDs above are the **closed output vocabulary** for
new AI26 formation candidates; the vocabulary revision is
`ai26-formations-2026-11-22`. This constrains *representation*, not theory:
new formations can be argued for in analysis and proposed for human codebook
revision, but free-form prose must not be issued as a canonical formation ID.
`other` and `unknown` are explicit **non-formation** fallback states, not
additional ideologies. Abstention and multi-label evidence are permitted.

Inclusion/exclusion boundaries for the existing six labels:

| Label | Include when source evidence supports | Do not infer merely from |
| --- | --- | --- |
| `existential_risk` | AI is articulated as threatening humanity's survival or analogous catastrophic future | Ordinary safety, reliability, regulation or incident reporting |
| `accelerationist` | Faster AI/technological development is advocated as politically or socially desirable | A favorable view of AI, product news or technical progress alone |
| `left_accelerationist` | Technology-positive development is tied to egalitarian, redistributive or postcapitalist transformation | Left politics alone, or generic innovation rhetoric |
| `ai_safety` | Alignment, evaluation, mitigation, pacing or governance of AI risks is substantively advocated | Passing reference to a safety rule or uncertainty alone |
| `critical_ai` | Structural AI power, labour, inequality, surveillance, ownership, discrimination or extraction is critically articulated | Every negative opinion of a model or single product failure |
| `anti_ai` | Opposition to AI broadly or a concretely specified AI deployment is directly expressed | Regulation, safety advocacy or dissatisfaction alone |

**Boundary cases requiring evidence:** (1) A company advocating independent
model evaluations while aggressively releasing products is not automatically
`existential_risk` or `accelerationist`; assess the explicitly articulated
claims. (2) An artist opposing unauthorized training may support a specific
`anti_ai` deployment opposition and/or `critical_ai` only if the text gives
the relevant claims; don't infer both from source identity.

**Counterexample:** A neutral article reporting that an AI company launched a
model, with no expressed ideological demand, must receive no formation label.

The prior audit found one label occupying about a quarter of the sample, but
its identity and evidence boundary cannot be validated from aggregate counts
alone. Agents must audit a stratified sample of that dominant label against
the above criteria, report false-positive/false-negative rates and **not**
claim the concentration problem has been solved by relabeling into `unknown`.

New-run postprocess stores the original phrase in
`metadata.original_formation_label`. An unrecognized phrase receives
`label=unknown`, `description=<original phrase>` and
`metadata.requires_label_review=true`; this is unresolved, not an inferred
ideology. All objects remain `PROVISIONAL` with
`corpus_validation_required=true`. Historical records are not silently
rewritten. Any corpus backfill requires a separately reviewed migration
and fixed-sample before/after assessment.

## Core signifier seeds (kind=signifier, PROVISIONAL)

Each seed carries the neutral candidate definition:

> Candidate signifier. Nodal, floating, empty, equivalential, differential,
> antagonistic or frontier roles must be demonstrated from evidence and, where
> necessary, corpus comparison. Frequency or semantic ambiguity is insufficient.

- artificial intelligence
- AI
- AGI
- frontier AI
- superintelligence
- AI safety
- AI regulation
- risk
- progress
- innovation
- economic growth
- abundance
- human flourishing
- stagnation
- deceleration
- existential risk
- catastrophic risk
- humanity
- extinction
- technological singularity

## Governance, pacing and geopolitical motifs

As of 2026-09-16 the public debate over frontier AI has sharpened around pacing,
competition, company responsibility, independent evaluation and coordinated
safety. These are **candidate relational terms**, not a new ideology taxonomy:

- safety
- pacing
- slowdown
- pause
- competition
- AI race
- innovation
- control
- loss of control
- recursive self-improvement
- recursive improvement
- autonomous agents
- agent swarms
- model autonomy
- liability
- accountability
- independent evaluation
- third-party evaluation
- audits
- safety audits
- red lines
- incident reporting
- standards
- regulation
- guardrails
- national security
- AI sovereignty
- technological sovereignty
- geopolitical competition
- China
- coordination
- safety coordination
- self-regulation
- antitrust
- antitrust exemption
- compute governance
- export controls
- open weights
- open source

Agents should track how these terms are articulated, by whom, with what demands,
frontiers and future imaginaries. Do not freeze an organization into one
formation because of one statement or one moment in the debate.

## Political-economy and Critical AI motifs

- labour
- job displacement
- job replacement
- automation
- ownership
- corporate power
- corporate concentration
- market concentration
- Big Tech
- public interest AI
- public infrastructure
- public control
- democratic control
- democratic AI
- open source
- open weights
- data extraction
- surveillance
- military use
- automated decision-making
- discrimination
- copyright
- creator rights
- creative work
- data centres
- data-centre moratorium
- energy
- water use
- environment
- infrastructure
- inequality
- extraction
- labour exploitation
- expertise
- authority
- accountability

## Future-oriented / sociotechnical-imaginary seeds

These are candidate future visions or motifs, not sociotechnical imaginaries by
themselves. Institutional stabilization must be shown across actors/documents.

- abundance
- post-work society
- postcapitalism
- fully automated luxury communism
- technological singularity
- cyborg
- human enhancement
- democratic AI
- public-interest AI
- AI for the public good
- sovereign AI
- national AI champions
- catastrophic AI future
- loss-of-control future
- authoritarian surveillance
- emancipatory automation
- mass technological unemployment
- human-AI collaboration

## Laclaudian / Palonen research vocabulary

The pipeline may retrieve these as conceptual guidance, never as evidence:

- articulation
- demand
- chain of equivalence
- chain of difference
- antagonism
- collective subject
- Us
- Frontier
- nodal point
- floating signifier
- empty signifier
- affective investment
- hegemony
- discourse / ideological formation
- sociotechnical imaginary

Safeguards:

- frequency != hegemony
- polysemy != floating or empty signification
- disagreement/negativity != antagonism
- sentiment != affective investment
- one future claim != stabilized sociotechnical imaginary
- one document != a validated ideological formation
- one actor statement != a permanent actor ideology

## Affect seeds (kind=target, PROVISIONAL)

Affect vocabulary is useful only when its target and political function are
explicitly evidenced:

- hope
- pride
- ambition
- confidence
- excitement
- fascination
- resentment
- anger
- fear
- anxiety
- contempt
- grief
- urgency
- dread

Do not infer an Us/Frontier position from affect polarity.

## Public actor/entity examples

These names are useful for entity resolution because they are already part of
the public paper/research design or the contemporary public AI debate. They are
not ideological labels.

People:

- Nick Srnicek
- Marc Andreessen
- Dario Amodei
- Sam Altman
- Demis Hassabis
- Mark Zuckerberg
- Jensen Huang
- Elon Musk
- Yann LeCun
- Eliezer Yudkowsky
- Stuart Russell
- Yoshua Bengio
- Timnit Gebru
- Emily M. Bender
- Émile P. Torres
- Gary Marcus
- Peter Sarlin
- Ray Kurzweil
- Donna Haraway
- Ernesto Laclau
- Chantal Mouffe
- Emilia Palonen
- Simon Lindgren
- Manuel DeLanda

Organizations/movements/institutions:

- OpenAI
- Anthropic
- Google DeepMind
- Meta AI
- NVIDIA
- xAI
- Andreessen Horowitz
- Machine Intelligence Research Institute
- Center for AI Safety
- Future of Life Institute
- Distributed AI Research Institute
- AI Now Institute
- Data & Society
- Algorithmic Justice League
- Electronic Frontier Foundation
- PauseAI
- Effective Accelerationism
- European Commission AI Office
- European Parliament
- Parliament of Finland
- Finnish Government
- Finnish Center for Artificial Intelligence
- Silo AI
- AI Finland
- OECD.AI

## Arenas

AI26 compares three public research arenas:

1. `elites` — AI labs, entrepreneurs, researchers, intellectuals and adjacent movements;
2. `grassroots` — mobilisation around employment, culture, surveillance, environment,
   data centres, AI safety and opposition/support;
3. `parliamentary` — parliamentary, electoral, party, government and policy discourse.

Arena membership is sampling provenance, not evidence of ideology. The three arenas
are dimensions of one AI26 discourse space and may be analysed/visualized together.

## Source-context cues

The public collection strategy now emphasizes rich source material over raw social
volume. Analysis should therefore be prepared to receive:

- RSS/blog/news-policy documents as the primary stream;
- scholarly abstracts/PDFs from arXiv and other public research indexes;
- YouTube transcripts without video/audio by default;
- bounded Bluesky/Mastodon/X social samples;
- linked webpages/documents discovered through social posts as separate canonical
  `WEB` sources with provenance to the originating post.

Source family is contextual/provenance information, not a credibility or ideology score.

## Seeding and update rules

Seeds enter memory as PROVISIONAL. Promotion or normalization requires the
resolution loop and human validation. New current-event vocabulary should
normally enter as signifiers/tags/motifs rather than expanding the top-level
formation labels. `other` and `unknown` are explicit fallback values for collection
metadata and should not be interpreted as empirical formations.

Public codebooks may be updated from the public paper, public situation reports
and documented public discourse. Never seed private corpus-derived surface forms,
private source lists, unpublished annotations, credentials or operational
infrastructure into this file.


## Wikipedia / Wikidata grounding

Phase 0 may seed the background graph from English Wikipedia and Wikidata, but the
knowledge-graph layer is strictly contextual. Prefer a project-local stable ID as
the database/graph identifier, attach a Wikidata QID as persistent external identity
when a clean mapping exists, and use the English Wikipedia title as the canonical
display label. Never invent a QID when resolution is ambiguous or missing.

The seed relation is explicitly different from analytical evidence:

- `actor -> seedFormation -> formation` means researcher/codebook context only;
- corpus-derived relations retain source/document provenance and review state;
- a later validated formation relation must be supported by corpus evidence.

Every graph edge should preserve provenance class, extraction method, timestamp or
observation period when relevant, and validation state. The four provenance classes
used by Phase 0 are `background_knowledge`, `researcher_seed`, `corpus_evidence`
and `llm_inference`.

The Phase 0 CLI seeder lives at `laclaugpt/laclaugpt_seed_graph.py`. It writes
MongoDB graph nodes, graph edges and query-driven RAG chunks. The RAG chunks are
explicitly marked as context rather than evidence so retrieved actor hints cannot
silently become model ground truth.

## RDF / SKOS bridge

Formation concepts are first-class `skos:Concept` +
`laclaugpt:Formation` resources. People and organizations use schema.org / PROV
types where possible. Wikipedia URLs are not primary keys. The public YAML contains
the current RDF mapping and seed-entity metadata so MongoDB can stay simple while
RDF/property-graph exports use stable semantic identifiers.

## RAG chunking policy

Do not paste the entire public codebook into each prompt. Retrieval units should be
small and typed: one formation, signifier/concept, entity card, research reference,
watch relation or methodological safeguard per chunk. The supplied chunks must be
logged with analysis provenance. Source text always has epistemic priority over seed
context for document-level claims.

## Context bibliography

The public RAG bibliography includes the foundational and recent context requested
for issue #174: Jasanoff on sociotechnical imaginaries; Srnicek & Williams and
Bastani for left-wing automation/post-work imaginaries; Gebru & Torres as a cited
Critical AI/TESCREAL framework rather than a universal classifier; Richter,
Katzenbach & Schäfer on AI imaginaries; Oldenburg & Papyshev on AI risk imaginaries;
and De, Lima & Zou on the politics of generative-AI safety. These references are
context material, not actor-level graph claims.
