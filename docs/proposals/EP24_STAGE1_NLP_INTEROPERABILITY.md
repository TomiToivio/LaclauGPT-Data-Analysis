# EP24 interoperability: Stage 0–1 (#866)

Keep Stage 1 detailed description; reuse Stage1Description and evidence manifest. Legacy topics/themes are candidate signifiers, not assigned empty/floating roles. ManifestoBERTa (https://manifesto-project.wzb.eu/information/documents/manifestoberta) is an optional policy-topic comparator, with reviewed many-to-many codebook crosswalk, version and unmapped cases. NewsMTSC (https://aclanthology.org/2021.eacl-main.142/) and NewsSentiment (https://pypi.org/project/NewsSentiment/) provide English target-dependent sentiment baseline; compare on reviewed FI/EN data with local LLM, not whole-document polarity. pysentimiento targeted sentiment is Spanish only (https://github.com/pysentimiento/pysentimiento). Pin versions, check licences and run offline before adoption.

Stage 0: retain source revision, original offsets, raw model label and mapped label; spaCy language-specific NER plus approved EntityRuler/PhraseMatcher aliases, then light local Gemma proposes missing textual spans, never invents offsets. Exact approved IDs first, typed fuzzy proposals next, verified public-reference snapshots only thereafter; unknown non-person creates provisional candidate, not auto-merged registry identity. Unknown PERSON gets anonymous local ID and restricted/grassroots privacy treatment, not inferred factual arena. Existing #833 registry owns normalization, review and API enrichment. Never query external services with restricted EP24 text or private names. AI26 en/fi allowlist permanent for current design; EP24 unrestricted languages, unavailable models explicitly abstain, no rejection for language.

Stage 1: supply Stage 0 candidates as attributed hints, recheck with transcript, OCR, imagery, audio, metadata; preserve prior mentions and add corrections/new evidence, never overwrite original offsets. Do not identify from faces/voices. Public person ID must be host approved; anonymize narrative and exports too. Sentiment targets entity/signifier/actor, speaker when supported, polarity positive/negative/neutral (mixed/unknown retained as compatibility states), evidence and justification. No sentiment inferred from mere mention; split conflicting voices. Affect remains displayed cue, not sentiment or Stage 2 investment.

| label | mapping / priority |
|---|---|
| PERSON | schema:Person if public verified; otherwise anonymous actor |
| ORG | schema:Organization; parties, AI companies, advocacy, agencies, universities; reuse parliamentary registry |
| NORP | groups or explicit ideology concepts; SKOS for ideology, not inferred personal affiliation |
| FAC, LOC, GPE | schema:Place / existing GeoSPARQL; geocode approved public places only via #843 |
| PRODUCT | schema:Product or existing software type; AI products |
| WORK_OF_ART | schema:CreativeWork; scientific and ideological works |
| EVENT | schema:Event; link DATE/TIME and place with evidence, distinguish reported vs verified |
| LAW | existing ELI/legal mappings or schema:Legislation |
| LANGUAGE | named language mention, NOT detected document language |
| DATE, TIME | OWL-Time / existing temporal model #846; preserve precision, relative anchor and unknown |
| PERCENT, MONEY, QUANTITY, ORDINAL, CARDINAL | retain raw mentions if emitted, optional statistics later |

English OntoNotes labels are canonical exchange categories, not guaranteed Finnish model labels. Inspect each model's actual ner.labels; map only valid equivalents; retain original label and unmapped status. No extra ontology imports. Sources for later reference acquisition: https://intelligence.org/, https://dair-institute.org/, https://www.datacenterwatch.org/, https://carnegieendowment.org/features/global-protest-tracker, https://incidentdatabase.ai/, https://artificialintelligenceact.eu/. Evaluate licence and source authority before collection; no new scraping or activation here. Events without supported date/place remain incomplete, not invented; no map pin for private locations. Reuse #843/#846 and Collection #723.

Acceptance: synthetic tests for typed mentions, candidate privacy, target links, event date/place links, source revisions, bilingual and EP24 language scope, competing sentiment targets, provenance, reviewed legacy crosswalk and graph projection. Actual models, registry wiring, runtime and real data validation remain pending.

LaclauGPT
