# Future enrichment: linked text, quoted posts, and attached media

**Status: design only.** Nothing here is implemented, enabled or scheduled. Both capabilities are
deferred until CSC Allas is available and AI26 returns to multimodal processing, per issue #594.
No code in this repository fetches linked pages, downloads media or requires Allas today.

---

## 1. Linked text and quoted posts

### What it would add

A post often carries its argument in what it links to or quotes. Today the corpus holds the post and
nothing else: `parent_source_url`, `mentions` and `hashtags` are preserved, a `quoted_text` field is
carried when a collector captured it, and that is the end of it. The enrichment stage would fetch the
text of linked articles/blogs/quoted posts and analyse **the author's framing beside the linked
material**, as two speakers rather than one.

### Design

```
author_day post ──► link extraction ──► fetch queue ──► text cache ──► enrichment doc
                                                 │
                                                 └──► failure ledger (status, reason, timestamp)
```

**Extraction.** URLs from the post text plus any `quoted`/`link` fields the platform API provided.
Each URL is normalised (strip tracking parameters, resolve redirects with a bounded chain), and a
canonical URL is stored next to the original.

**Fetch policy — the part that must be conservative.**
- `robots.txt` is checked; a disallow stops the fetch and is recorded as `blocked_by_robots`.
- Paywalls and login walls are *not* bypassed. A 401/402/403 is a recorded failure, not a puzzle.
- One fetch per canonical URL per study, ever, with the timestamp and the response body hash kept.
  The cache is keyed by canonical URL, so the same article linked by twenty accounts costs one fetch
  and is analysed once.
- Fetches are bounded: max bytes, max redirects, timeout, and no crawling beyond the linked page.
- Fetched text is **untrusted source data**. It never enters a prompt as instruction; prompts delimit
  it explicitly and the analysis stage is told it is quotation.

**Association with author-days.** A linked page is *not* folded into the author-day's `text`. It
becomes a sibling evidence object:

```
author_day  ─┬─ posts[]            (what the author said, untouched)
             └─ linked[]           (canonical_url, fetch_status, body_sha256, title, retrieved_at,
                                    quoted_spans[], analysis_ref)
```

So the analysis sees the post and the linked text as separate speakers, and a quotation can cite
either one. When the same page is linked by many authors it is analysed once as a source and reused;
the per-author framing is analysed per author-day. Nothing is counted twice because the author-day
count and the linked-source count are separate counters.

**Attribution rules.** Linking is not endorsement and quoting is not agreement. The analysis output
must keep "author says X about source S" separable from "S says Y", with the evidence ids of both.

**Failure handling.** Every attempt is recorded: `ok`, `http_404`, `http_403`, `blocked_by_robots`,
`too_large`, `not_html`, `timeout`, `redirect_loop`, `binary`. A failure is data about the discourse
too — a paywalled source cited by many accounts is a fact about the field.

**Dependencies.** Nothing new: stdlib HTTP plus the existing text extractor. The open question is
storage of fetched text — this belongs in Allas once it is funded, because it is bulk content that
does not belong in the Mongo corpus.

---

## 2. Attached images and videos

### What it would add

Media carries argument (charts, screenshots of statements, video clips of speeches). Today the
collector records `media_references` and AI26 deliberately downloads nothing. The future pipeline
would store media in **CSC Allas**, preprocess it, and combine its outputs with the author's message.

### Design

```
post ─► media reference (url, type, declared size)
     ─► download (bounded, resumable) ─► Allas object  s3://LaclauGPT-AI26/media/<sha256>
     ─► checksum + provenance record in Mongo ─► preprocessing (OCR / transcription / frames)
     ─► existing multimodal stages: frame step (images, video frames), video step
     ─► combined with the post text and the author-day context
```

**Storage contract.** Objects are content-addressed: `media/<sha256>` plus the original extension.
The Mongo record keeps `allas_key`, `sha256`, `bytes`, `content_type`, `retrieved_at` and the post id.
Deduplication is free by construction — the same image posted by fifty accounts is one object.

**Preprocessing.** Images: OCR plus dimensions. Video: audio track transcription plus a bounded frame
sample. Every derived artefact carries the source checksum, so a reader can tell what produced it.

**Ownership and attribution.** Media attached to a repost or a quote belongs to the original author,
not to the account that amplified it. The media record therefore points at the *originating* post id
where the platform exposes it, and analysis distinguishes "the author's own image" from "an image the
author is amplifying".

**Provenance and failure.** Download status per reference: `ok`, `too_large`, `http_403`,
`removed_by_platform`, `unsupported_codec`, `timeout`. Media that disappears from a platform stays in
Allas with its checksum, because the citation depends on it.

**Access and quota.** Allas quota is per project, and the S3 API does expose the RGW view of it — on a
bucket `HEAD`, not on a PUT:

```
x-rgw-bytes-used        65 600 974 745        used
x-rgw-quota-user-size   10 995 116 278 000    10 TiB user quota
x-rgw-quota-bucket-size -1                    unlimited per bucket
```

Measured 2026-11-30 on `LaclauGPT-AI26`. Those are the *storage user's* numbers, which is not
necessarily the CSC project quota, so they are a ceiling and not a promise — but they are enough for
a pre-flight: a media stage can refuse to start a batch whose declared upper bound does not fit,
instead of discovering the quota on the first refused PUT. (The authoritative number remains at
`my.csc.fi`, and a 5-byte PUT is still the empirical test.)

**Authorization is not the same as capacity.** Allas being writable — it is, as of 2026-11-30 — and
Data-Visualization #383 authorizing archival do not authorize *analysis* on media. This document stays
a design, and AI26 stays text-only until that is decided separately.

**Dependencies.** Allas credentials (S3 keys via `allas_conf -k`, endpoint `https://a3s.fi`); boto3
with `request_checksum_calculation="when_required"` (RGW rejects chunked uploads with a 411 without
it); the existing `frame` and `video` stages; a transcription backend for video audio.

---

## What must be decided before either is built

1. **Storage budget.** Allas quota is a project-level number; media retention multiplies it.
2. **Retention policy.** Keeping every fetched page and every image forever is a choice about cost
   and about other people's content.
3. **Legal/ethical line for linked text.** Public pages only, robots honoured, no paywall bypass —
   and a documented position on archiving pages that later disappear.
4. **Analysis contract.** Whether linked and media text are separate documents, attachments to the
   author-day, or their own stage outputs. This document proposes attachments with their own ids;
   the Data-Visualization export contract has to agree before anything is built.
