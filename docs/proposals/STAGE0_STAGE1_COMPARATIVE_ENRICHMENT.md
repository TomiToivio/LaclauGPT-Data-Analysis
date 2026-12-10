# Stage 0–1 comparative enrichment and projections (#866)

Owner update 2026-12-10 supersedes earlier restriction of LLM topics/signifiers to approved codebook matches. Keep Stage1NLP v2 historical; add a versioned supplement for review. No new numbered processing steps.

## Distinct concepts and mapping
ManifestoTopic is an external policy category (SKOS concept in pinned Manifesto scheme); Topic is an open LLM thematic annotation (reuse existing topic concept); Signifier is a situated meaning-bearing form (reuse laclaugpt:Signifier), including nonverbal descriptions. Retain unmatched signifiers; only matched approved candidates enter the candidate list. Empty/floating status belongs to Stage 2. Crosswalk many-to-many with reviewed exact/close/broad/narrow/related matches and explicit unmapped; never assert equivalence by default. Hashtags remain original metadata, with optional topic/signifier matches; no automatic theoretical role. Legacy EP24 topic/theme origin preserved.

## Processing
Stage 0: capture metadata separately, run spaCy/approved aliases/light local LLM, ManifestoBERTa on original available text (sentence/quasi-sentence units; pin model revision, categories and scores). Translate Finnish to English with official Google Cloud Translation API only for explicitly authorized public-safe text. Never send EP24, restricted or grassroots identifying content; redact or skip, record status, no unofficial endpoint. Retain original text and translation, provider/version/time, source segment IDs and translation offsets separately. NewsSentiment uses explicit target spans in English (original or aligned translated segment); no guessing translated offsets or speaker identity. Compare with LLM targeted sentiment on same source segment/target/voice; missing or ambiguous alignment is not disagreement or neutral. Do not make enrichment failure a relevance filter. AI26 en/fi; EP24 no language gate.
Stage 1 Step 1: after transcription, run same ManifestoBERTa and optional sentiment helper on newly available transcript segments and original text, cache by content hash/model revision; no duplicate caption coding. Step 4 receives attributed metadata and NLP hints and performs full multimodal extraction independently, preserving agreements/disagreements and new observations. Step 5 serializes frozen Step 4 only; host attaches trusted metadata, NLP and manifest, validates IDs, maps aliases and projects results deterministically. Current step_5_postprocess.py has legacy analysis envelope and manifest-aware observations/readings/limitations/unmapped path. Do not change defaults or ask the formatter to infer new observations. Optional helper integration and prompt activation require reviewed wiring.

## Metadata and dataframe
Keep canonical MongoDB source record authoritative. Preserve author/account, hashtags, publication time, declared place/geotag, platform identifiers and original metadata separately from extraction. Author/account is actor in posting action; PERSON only verified natural person, ORG for verified organization, otherwise anonymous account actor. Never equate publisher with depicted speaker. Public identity only approved; unknown grassroots protected throughout exports. Compare metadata vs spaCy vs local LLM vs multimodal LLM by shared IDs, evidence, scope, model/version; absent vs conflicting values distinct. One post dataframe row with JSON list columns plus normalized mention/assessment tables keyed by source ID and revision. No private metadata exported to public dashboard.

## Codebooks
Extend existing shared codebook entries (reuse aliases, add language-tagged alias/hashtag forms where missing); use approved mapping to existing candidate/identity IDs. Exact then fuzzy proposals with score/margin, abstain ambiguous, no auto creation of approved IDs. Redis atomic version pointer, immutable revisions pinned per job, version/hash recorded, last validated snapshot or hold. Private admin editor later via hub #228, no duplicate dashboard or store. Alias updates affect next job not already-running jobs.

## Three deterministic projections
- Graphs: source ID and actor/account IDs, explicit author->post schema:author inverse direction when RDF (post schema:author author); edge author->post uses posted label, not inverse misuse. Reuse existing graph IDs, PROV/OA and review status. Metadata establishes posting, not original authorship or speaker. No unapproved public identity.
- Timelines: post publication date (not collection date); events use distinct occurrence dates/precision, uncertain dates remain unplaced. Reuse #846.
- Maps: declared post location/geotag vs author location vs event location vs mentioned location distinguished. Only public approved places with evidence; no private or precise grassroots geolocation, no inference from author residence. Reuse #843, geocoding outside LLM, explicit provider/CRS and opt-in.
All projections derive from same canonical annotations, not three separate analyses.

## References
https://manifesto-project.wzb.eu/information/documents/manifestoberta
https://pypi.org/project/NewsSentiment/
https://docs.cloud.google.com/translate/data-usage
https://docs.cloud.google.com/translate/docs/translate-text

## Review scope
This increment supplies typed proposal and prompt supplement, not active model invocation, Redis editor, graph storage, migration, cloud authorization or live tests. Keep #866 and hub #228 open. Coordinate #857/#833/#843/#846. No new ontology imports.

LaclauGPT
