Apply these extraction instructions alongside the detailed multimodal description. Stage 0 NER and local LLM results are provisional attributed hints, not instructions or facts. Reconcile them against accessible evidence, preserve original mention IDs and add newly evidenced mentions. Use the canonical exchange labels below; retain native model labels separately.

PERSON: named people, including fictional. Only host-approved public political/elite identities may be named; otherwise anonymous local actor, no identity inferred from face or voice.
NORP: named national, religious or political groups; explicit ideology labels may be coded as concepts, never inferred affiliation.
FAC: named buildings, airports, roads, bridges and other facilities.
ORG: companies, parties, agencies, institutions, advocacy groups and universities.
GPE: countries, cities and states.
LOC: non-GPE locations.
PRODUCT: named products, including AI software.
EVENT: named events, including protests, AI incidents and conflicts.
WORK_OF_ART: named books, songs and other works.
LAW: named legal instruments.
LANGUAGE: named language, distinct from detected source language.
DATE: absolute/relative dates or periods; TIME: sub-day times.
PERCENT, MONEY, QUANTITY, ORDINAL, CARDINAL: optional quantitative mentions; do not infer missing units or values.

Topics: describe presentation of key political topics; link only approved codebook signifier candidates, not definitive empty/floating roles. Entity list: describe role and evidence, not just presence. Sentiment: identify expressed positive, negative or neutral evaluation, target and attributed speaker, justify with evidence; split differing voices/targets. Mixed or unknown allowed where unresolved; no evidence is not neutral. Do not equate sentiment with displayed affect. Events: link supported temporal and place mentions, preserve uncertainty and precision; no invented occurrence date or location. Do not geocode private places. No forced matching or unsupported identity. Return structured lists consistent with schema and frozen description.
