# AUTHOR/DAY aggregation for short-message services (issue #594)

A single post is often too thin to carry a Laclaudian reading. Running the whole pipeline on it
anyway costs a job and yields a fragment. **AUTHOR/DAY** is the derived Analysis input for
short-message services: everything one account said on one calendar day, composed as one logical
document in which the individual posts remain separate communicative acts.

Raw collection is untouched. Every post stays individually and losslessly stored in
`ai26__records`; the aggregation is a derived view and never a replacement.

## What it does

`src/laclaugpt_data_analysis/author_day.py` groups records by:

```
project_id + platform + the platform's own stable account id + calendar day
```

and produces one document per group:

| field | meaning |
| --- | --- |
| `id` | `author-day:<project>:<platform>:<account>:<day>` — deterministic, independent of insertion order |
| `identity_basis` | what `<account>` actually is: `native:actor_id` / `metadata:author_id` (a stable platform id) or `handle` (the fallback, see below) |
| `posts[]` | each post with its own `post_id`, `source_url`, `created_at`, `text`, `language`, `kind`, `parent_url`, `author_claim` |
| `text` | the analysis input: posts in chronological order, each wrapped in `<<post id=… url=…>>` so a quotation can name the post rather than "the day" |
| `content_hash` | sha256 over post ids, timestamps, kinds and texts — the change detector |
| `version`, `supersedes` | a late or edited post produces version N+1 of the *same* document, not a second document |
| `chunks[]` | `document_id#cN` with the post ids each chunk carries, when a day exceeds `--max-chars` |
| `post_count`, `own_post_count`, `amplification_count` | counting posts is not counting ideology |

### The rules that keep it honest

- **Never by display name, and a handle only as a last resort.** The account id is searched for in the
  platform's own namespace first: `source_native_ids` (`actor_id`, as ACDT imports store it, then
  `author_id`, `user_id`, `account_id`) and then `source.raw_metadata`. Only when none is present does
  grouping fall back to `source.author`, the handle. `identity_basis` records which one happened, so a
  document never implies a stability its records do not have. Two accounts that both display "Alice"
  stay two documents, and the same handle on X and Bluesky stays two documents: no cross-platform
  identity resolution is attempted here at all.
- **Never a silent UTC fallback.** `--timezone` cuts the day; an unresolvable zone is an error,
  because moving the boundary moves posts between documents.
- **Duplicates and edits collapse.** The later `collected_at` wins: it is the version the platform
  was serving most recently. The older copy is not counted again.
- **Amplification is labelled, not attributed.** A pure repost (`RT @…`, or a `post_kind` the
  collector declared) is `kind: repost`, `author_claim: false`. It stays in the document as evidence
  about the author without becoming their claim. Absent a marker the post is `original` — the module
  never guesses that a post amplifies someone else.
- **Replies keep their parent** and remain the author's own act.
- **A refusal is a refusal.** No account id, no timestamp, or no `project_id` raises rather than
  landing the post in a bucket named "unknown".

### Chunking

A day larger than `--max-chars` is split into `chunks[]` for bounded jobs, but it stays **one logical
document**: the id, the post ids and the evidence are unchanged, and each post appears in exactly one
chunk. `--max-chars 0` disables chunking.

## Running it

```bash
python scripts/build_ai26_author_days.py --since 2026-11-01 --until 2026-11-08            # dry run
python scripts/build_ai26_author_days.py --since 2026-11-01 --until 2026-11-08 --apply    # write
```

Writes to `ai26__author_day`. Dry run by default, text only, no media fetch, no object storage.
Re-running with no new posts reports `unchanged 195` and writes nothing.

## Eligibility: aggregation is not a route into the corpus

Each post keeps the relevance gate's own decision (`handoff.status`), and the author-day aggregates
it without overruling it:

```
eligibility:
  posts_eligible        1
  posts_ineligible      0
  aggregate_eligible    true
  contributing_post_ids [ ... the posts that carry the decision ... ]
  excluded_post_ids     [ ... the posts the gate refused ... ]
  rule: an author-day is analysable when at least one of its posts passed the gate
```

An aggregate decision therefore always has citation ids behind it, and a day whose every post was
refused stays refused.

## Rebuild detection

The document stores a `payload_hash` over everything except the volatile fields (`built_at`,
`version`, `supersedes`). A re-run with no new posts writes nothing; a change in *how* the document
is derived — a new field, a corrected rule — rewrites it. Comparing only the posts' `content_hash`
was not enough: it left documents without fields added later.

## Pilot on live AI26 data, 2026-11-01 … 2026-11-07

```
records read        593
posts               593   (own 593, amplification 0)
author-days         195   (singleton days 78, chunks 2)
characters          156,807
job reduction       67.1%   (one job per author-day instead of one per post)
processing          wall 5.7 s, cpu 0.8 s, maxrss 52 MB (dry run over the week)
platforms           x 140 documents, bluesky 48, mastodon 7
```

Every post id in a sampled document resolved to its stored record (5 of 5), so evidence stays
traceable from the document back to the individual message.

**Reading the comparison honestly.** 67 % fewer jobs is a statement about job count, not about
quality: 78 of the 195 days are single-post days, which is where the reduction is weakest and where
aggregation changes nothing analytically. `amplification 0` is not a finding about these accounts —
it means no post in this window carried a repost marker our collectors record, so the repost rule
never fired. Whether author-days analyse *better* than single posts is what the pilot has to be run
through the stages to establish, and that needs GPU capacity the analysis host did not have.

## Integration and rollback

The module is deliberately a pure function over records plus a small CLI, so it can be adopted in
three steps without touching the locked Phase 1 method:

1. **Now (this issue):** documents are materialised in `ai26__author_day` and inspected. Nothing in
   the analysis path reads them yet.
2. **Pilot:** point the analysis handoff at `ai26__author_day` for a bounded window and record the
   outcomes (relevance decisions, evidence quality) against the individual-post baseline.
3. **Rollback:** the feature is a collection choice, not a code path — deleting the collection and
   re-running the handoff restores per-post analysis exactly.

The relevance gate keeps its own semantics: an author-day inherits the union of its posts'
eligibility, and any aggregate-level decision must cite contributing `post_id`s from the document.

## Known limitations

- **The corpus in hand is grouped by handle.** `source.author` is a renameable, display-level identity,
  and today it is all the AI26 records carry: the X collector maps a stable `author_id` and a
  `quote_tweet_id`, but `normalise()` does not carry them into `source_native_ids` or `raw_metadata`, so
  `identity_basis` reads `handle` for live data and ACDT-imported records are the ones that read
  `native:actor_id`. A rename therefore splits one account into two documents, and two accounts sharing
  a handle at different times would be merged. Closing that needs the Collection-side contract change
  (carry `author_id`; see also the quote ids below), not a smarter heuristic here.
- **Quote edges are unavailable for the same reason.** `quoted_text` is read when present, but no
  current collector writes it; `quote_tweet_id` is discarded at normalisation. Message-level quote and
  repost edges for SNA/DNA therefore have to come from the raw capture until the contract changes.
- The `kind` taxonomy depends on what collectors record. Without a `post_kind` and without an
  `RT @` marker, a repost is indistinguishable from an original post; this is reported, not guessed.
- Author-days do not yet enter a model call: GPU capacity on the analysis host was the blocker
  during this work, so the quality half of the comparison is unmeasured.
- Timezone is per run, not per account: a study that wants local-day boundaries for Finnish accounts
  and UTC for US accounts would need a per-account rule, which is intentionally not guessed here.
- **Not yet done, and deliberately not half-done:** a compare-and-set current-revision pointer (today
  `version`/`supersedes` make the history readable but nothing stops an older revision being read),
  chunk-level span mappings into the original post text for exact quote offsets, and message-level
  SNA/DNA export that keys edges on `post_id` rather than on the author-day.

## Evidence offsets and bounded chunks (builder 1.2, derived schema 1.1.0)

The derived author-day document and each materialised chunk now carry `spans[]`.
Offsets are half-open Python Unicode character offsets: `text_start/text_end` address
that document or chunk's rendered text, and `post_start/post_end` address the exact
original, untrimmed post. Each span retains the original post ID, canonical source
URL, kind and author-claim flag. `resolve_post_span()` rejects evidence crossing
post boundaries or containing generated boundary markers. No new canonical source
schema or external content is introduced. A blank post remains in the logical
post list but has no textual evidence span.

Chunks now contain the actual bounded analysis text. Their `characters` count
includes boundary markers; a very long individual post can span multiple chunks
with the same post ID and disjoint source offsets. Count logical posts from the
parent document, not chunk occurrences. A budget too small for a boundary fails
explicitly. Older derived schema 1.0.0 documents have no offsets; rebuild the
full author-day window from the original collection to migrate. The schema
and builder versions are included in the payload hash; old data is not guessed.

## Current revision publication fence

The materialiser requires a unique index on derived document ID for apply mode.
It inserts the first version or updates using a compare-and-set predicate over
ID, previous version, payload hash and observation timestamp. A concurrent write
is refused rather than silently overwritten. A build that began earlier than
an already published observation is refused; an unchanged apply only refreshes
the observation fence, not the semantic version. `--limit` is dry-run-only to
prevent truncating a group in persisted data. Use complete calendar-day windows
and synchronized clocks; this is not a Mongo snapshot transaction or a guarantee
that downstream analysis outputs are current. The pipeline must still check
revision/hash when publishing analysis, DNA/SNA and dashboard results.
