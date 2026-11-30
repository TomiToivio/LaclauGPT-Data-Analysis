# AI26 AUTHOR/DAY pilot (#594)

> **Design record — the adapter described here was not merged.** This note was written for a
> canonical-record adapter exposing `aggregate(records, project=…, dataset=…)`; the implementation that
> did land is the derived-document builder in `src/laclaugpt_data_analysis/author_day.py`, documented in
> [AUTHOR/DAY aggregation](AI26_AUTHOR_DAY_AGGREGATION.md). Its test file was removed because it imported
> an API the merged module does not provide. What follows is kept because the reconciliation notes are
> still the reference for the open items: stable producer-side author ids, revision compare-and-set,
> chunk span mappings and message-level SNA edges.

This is a **shadow-input preparation adapter**, not a live queue migration. The seven TOMI-LOCKED scientific steps are unchanged. Raw Collection records are authoritative and must not be overwritten.

## Run a bounded comparison

Export a copied, complete AI26 day/sample into canonical JSONL under data/. Include stable platform author ID (source_native_ids.author_id/account_id, source.extensions.author_id or source.raw_metadata.author_id/account_id), source URL, timezone-aware creation time, text, and explicit repost/quote/reply metadata. Do not derive authors from display names. Validate actual producer fields against synthetic fixtures before use.

```sh
python -m laclaugpt_data_analysis.author_day data/exports/copied-posts.jsonl data/exports/author-days-pilot.jsonl --dataset ai26 --max-posts 500
```

The output is a new file; existing output is never overwritten. The CLI reports input/output counts, preparation time and rejected identities. Run the existing bounded Laskin text runner on the copied original and derived samples separately, with the same model/config and complete sample bounds. Verify adapter compatibility with the canonical importer before the experiment. No live queue is claimed by this adapter.

A synthetic repeat/late-arrival fixture demonstrates 3 input rows (one duplicate) -> 1 author-day for two unique messages. This is not an observed AI26 model quality or timing result. Record actual run time, relevance decisions, evidence recall/precision, attribution errors, contradictions and abstentions in a private pilot report after a live authorized sample is available.

## Remaining production integration

- Verify native author IDs and post-kind metadata for X, Bluesky and Mastodon with Collection. Missing IDs are quarantined rather than guessed. Other short-message platform aliases need validated mapping. A quote whose source text mixes commentary and quoted content needs explicit segmentation before model use.
- Add an Analysis-owned aggregate store; keep canonical original source URLs unchanged and use the derived URN only for the new analytical object. Existing canonical metadata fields carry the membership and offsets; no schema version bump for this pilot. Keep message-level relations in raw records. Add canonical roundtrip and original-post evidence mapping tests before live deployment.
- Integrate upstream of `distributed_worker.seed_ready_tasks` / relevance gate; do not write synthetic handoffs into Collection-owned MongoDB. Publish idempotent revision-keyed tasks from the derived store. Use a separate pilot run identity to avoid existing results. Debounce changes, compare semantic content hashes, finalize on timezone boundary, re-open on late edits and use compare-and-set current revision pointers so older results cannot supersede newer ones. Ensure only current revisions contribute to counts.
- Oversize groups are explicitly rejected in this bounded adapter, not truncated. Implement bounded chunks with global span mappings and parent-level synthesis before production; reconcile chunk evidence rather than summing labels. Keep post-level SNA edges and map DNA/discourse quotes to original post offsets; abstain on cross-boundary or ambiguous attribution. Version any future prompt revisions; preserve scientific steps and existing theory.
- Pilot flag off by default in live runtime, with individual-message fallback and a separate comparison namespace. Verify real-time Laskin/Roihu concurrency, dashboard counts and rollback before enabling. No EP24 changes.

## Deferred design: linked text and quotes

Collection owns authorized retrieval; Analysis consumes typed evidence. Future optional enrichment should resolve direct URLs with SSRF-safe redirect/DNS validation, limits, MIME and access checks, no access bypass. Cache canonical URL + content hash + retrieval time, preserve original URL, quoted author/source ID, extraction version, language, errors and immutable text snapshot. Separate author commentary, third-party quote, linked article and repost as distinct typed segments; analyze framing and relationships without equating linking with endorsement. Use bounded context and separate linked-item analysis if needed; deduplicate by canonical source identity without deleting links. Treat retrieved text as data, never instructions.

## Deferred design: multimedia

Allas is now reported working; Data-Visualization #383 authorizes archival independently, **not analysis**. Collection owns downloading images/video/PDF attachments, Allas object references, checksums and retry/verification state. Analysis later consumes verified AI26-only references, stages authorized media with limits and cleanup, runs preprocessing (OCR/transcription/frame extraction as applicable), Frame and Video steps, and joins findings to original post IDs/timestamps and author-day context. PDF extraction is also deferred. Cache by attachment hash + model/config version, preserve post-to-media relations and original/quoted speaker distinctions. Keep unavailable files explicit, not fabricated. Never access EP24 or expose private media through public dashboard. No new fetch jobs, media/model execution, or Allas requirement in this issue until explicitly authorized.

## Handoff

Coordinate producer metadata with Data-Collection and derived/current-revision semantics with Data-Visualization. The bounded adapter is intentionally not sufficient to close #594: live relevance/analysis integration, revision scheduling, chunking, evidence attribution, SNA/DNA export and empirical comparisons still require verification.
