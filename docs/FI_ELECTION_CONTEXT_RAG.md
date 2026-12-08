# Finnish election context RAG (issue #797)

This extends the AI26-only FalkorDB prototype. The public seed is a reviewed
background resource, not a collected post or an analytical observation.
MongoDB remains authoritative. Nothing activates automatically.

## Ontology v1 (additive, existing graph unchanged)

- `ContextEntity`: stable ID, display name, entity kind, multilingual aliases.
- `ContextSource`: source ID, URL, primary/secondary authority.
- `ContextFact`: versioned ID, paraphrased claim, source locator and retrieval date.
- `ContextFact -[:ABOUT]-> ContextEntity` and
  `ContextFact -[:SUPPORTED_BY]-> ContextSource`.
- `ContextAnalysisRun -[:DERIVED_FROM]-> ContextAnalysisRecord`: approved
  run metadata, model, prompt/output digests and codebook revision, never raw prose.
  This is a minimal projection, not a replacement for the existing Phase 1
  multimodal schema or Stage 3 analytical graph. No private actor identities,
  EP24, grassroots IDs, inferred affiliations or automatic entity merges.
- Fact revisions must receive a new version; never silently rewrite a reviewed fact.
  Run IDs are content-addressed. Run seeding serially; no concurrent writers.

Initial seed: six entity concepts and 11 paraphrased facts retrieved 2026-12-08
from the Ministry of Justice and Finnish Wikipedia. Wikipedia is secondary;
verify legal claims against Finlex before using them as current legal facts.
No full page text is stored. The seed can be used without a database.

## Commands

From the repository root, install the existing optional FalkorDB dependency.
Set `LACLAUGPT_FALKORDB_ENABLED=1`, host, port and scoped credentials in the
private environment, on an authorized AI26-only service.

```bash
python -m multimodality.context_graph seed
python -m multimodality.context_graph retrieve --term Eduskunta --graph
python -m multimodality.context_graph match --term Edusknta
python multimodality/step_4_social_semiotics.py --text 'synthetic example' \
  --rag-query Eduskunta --rag-falkor --output rag-experiment.md --no-save
python -m multimodality.context_graph project --manifest approved-run.json
```

Omit --rag-falkor for the checked-in seed. Omit --rag-query for the
unchanged Step 4 baseline. Context is appended in a separately marked
user-prompt block, not the methodological system prompt. It is not evidence
of what occurred in a video. A provenance sidecar records the facts and status.
On retrieval failure the baseline runs and the sidecar records unavailable.
Use a separate output directory/dataset copy for augmented experiments.
The operator explicitly selects a public canonical term; no private transcript
is sent to an external search service. Fuzzy suggestions are for human review;
unknown, ambiguous and non-exact matches never automatically inject context.

The projection manifest must contain project_id=ai26, approved_for_graph=true,
public_role_verified=true, arena=parliamentary or elite, source_id, run_id,
model, prompt_sha256, output_sha256, codebook_revision. These flags attest to
upstream review, not automated verification. Only approved canonical exports
belong in this graph. The projection deliberately does not import prose.
Use scoped writer credentials for import and read-only credentials for RAG.

## Public source/API expansion

The source registry in #785 is the upstream discovery list. Prioritize:
Vaalit.fi election facts, Finlex legislation, Eduskunta open data (parliamentary
records), Statistics Finland StatFin (aggregate results), ParliamentSampo
(historical parliamentary records), POHTIVA (party programmes), Wikidata
(public institutional identifiers). Keep retrieved date, source locator,
license, authority and stable IDs. Do not copy entire webpages or send private
post text to these services. Review source facts and aliases before graph import.

## Tests

```bash
python -m unittest discover -s tests -p test_context_graph.py -v
TEST_FALKORDB_PORT=16389 python -m unittest discover -s tests -p test_context_graph.py -v
```

Second command requires an empty, isolated, disposable FalkorDB on loopback.
It tests real Cypher, duplicate seed and run imports, and retrieval parity.
No production service is touched by these tests.

Public-source refresh tools (explicit network operation; no automatic ingestion):

```bash
python -m multimodality.context_sources wikipedia > wikipedia-review.json
python -m multimodality.context_sources vaalit > vaalit-review.json
```

Wikipedia uses the MediaWiki API with revision IDs; Vaalit.fi uses bounded HTML
text extraction. Each snapshot contains a digest and timestamp, is marked
needs_review, and must be paraphrased and verified before updating a seed.
Never commit the unreviewed full snapshot. Other APIs in #785 remain planned.
