# AI26 live intake and relevance policy (issue #767)

## Current delivery

The read-only coverage reporter from #768 is already merged. The results and
coverage generations remain unchanged. Live scheduling on the three named host
wrappers changes from source-tier/oldest backfill to publication time:

| Host | Live selection | Decision model candidate (disabled) |
| --- | --- | --- |
| Laskin | newest text-only records | local d3:4b |
| NooPunk | newest videos first, then newest text-only | clef:cloud, explicitly authorized per record |
| CSC Roihu | newest videos first, then newest text-only | local d3:4b |

A live record must have a known publication time within seven days, be ready,
and satisfy the existing study floor/upper bound. This is a conservative
rolling live-window policy for the large backlog, not deletion or a scientific
exclusion. Old records remain ready for an explicit historical backfill; no
capture-date substitution. Non-video media-only attachments are left pending
for a separately reviewed route. AI26 text-only Collection policy is unchanged.
The Finnish sample must use its existing frozen/isolated run, not this new live
window. TikTok pilot runs retain their own selection and namespace.

Redis transport uses the existing shared-leased streams with distinct text and
video suffixes, and the same underlying Mongo result identity. Video-capable
hosts must have an explicitly media-enabled Analysis profile and authorized
access to existing media. Roihu video-first requires explicit media/frame/video opt-ins and authorized Allas/S3 settings in both login and compute preflight; legacy remains text-only. Never synthesize media readiness or automatically
download missing objects. Both video and text queues are seeded newest first;
FIFO retries may precede newly seeded items within a modality. Strict
preemption of a running job is not promised. At claim time recheck readiness,
revision and the rolling age, acknowledging out-of-window deliveries without
marking source records completed or excluded.

### Deployment gate

Do not start old and new queue consumers in parallel; the legacy and new stream
leases are scoped to their respective streams. Drain/stop old workers, verify
no in-flight claims, preserve all old queues, refresh frozen manifests at the
reviewed commit, check current-generation coverage and validate the three host
profiles. Then run one bounded synthetic/authorized smoke per host; verify
publication ordering, media route, no duplicate durable writes, and rollback
by stopping new consumers before explicitly selecting the legacy backfill.
Set LACLAUGPT_AI26_LIVE_SCHEDULING=1 in all three approved private host profiles only after the coordinated cutover; cron auto-refresh alone must not activate it. Manual backfill uses the legacy worker
with LACLAUGPT_AI26_LIVE_ROUTE=legacy (or the direct worker with the setting unset). No live start or Slurm submission occurred
from this PR.

## Inactive candidate: post-Finnish-sample relevance v2

The candidate code and public keyword proposal live in
`ai26_candidate_filter.py` and `codebooks/public/ai26_relevance_candidate_v2.yaml`.
**They are not called by the existing Step 0 ledger.** Do not activate until
the Finnish sample is processed, keywords and account registry are approved,
and a separate versioned shadow comparison validates recall, precision,
language, uncertainty, source-type differences and privacy. No old relevance
exclusion or analysis record is overwritten. A future activation must key its
sidecar on policy, registry, keyword, model and prompt revisions.

1. For a verified pre-approved account, retain its documented sampling arena
   and admit the contribution without a keyword requirement. This includes
   approved AI protest organizations. These are intake decisions only.
2. Exception: mainstream news articles always use content filtering, even
   from an approved publisher. This resolves the owner's news-filter request
   separately from approving the parliamentary media account. Collection
   must retain enough original text for this change and replace its old
   keyword gate only after the sample.
3. For an unlisted account use grassroots as the provisional sampling route.
   This is not a verified ordinary-citizen role or a public identity. Require
   downstream anonymity/privacy review; keep original canonical identity in
   restricted records. Public role evidence is separate from arena. Preserve
   overlap/unknown context under ai26-arenas-v1.
4. Finnish: AI or general political discourse; English: AI discourse.
   Other/unknown languages remain pending until an approved language policy.
   Use Unicode-normalized token/phrase matching with explicit Finnish
   inflection prefixes, full available textual fields including descriptions,
   body, title, usernames, hashtags, quotes, replies and transcripts. Keywords
   are high-recall selection cues, not ideology or proof of relevance.
5. Keyword misses go to the typed decision-model candidate. Failures or
   uncertain outputs go to review, not exclusion. NooPunk's cloud model
   requires separate explicit authorization and a verified public role;
   never submit ordinary/unverified participant evidence or identifying
   quotes to cloud. The local model can be evaluated on restricted material
   only in its authorized environment. The model card documents
   [Clef cloud](https://ollama.com/library/clef) and
   [d3:4b](https://ollama.com/library/d3:4b); check installed Ollama support
   for the typed endpoint before activation, no silent fallback.
6. Party affiliation and known public AI ideology are registry metadata only
   when independently evidenced, versioned and time-scoped. Do not assign
   ideology by username, keyword, arena, employer, party or group membership.
   Never attach political beliefs/affiliations to unlisted ordinary citizens.

## Collection coordination (Collection #666)

- Elite: USA and China AI cores; diversify Finland/EU semiperiphery and
  Global South periphery. These are sampling hypotheses, not empirical ranks.
- Parliamentary: Finnish politicians, parties, public officials,
  universities and mainstream media comprehensively where feasible; initial
  US politician scope Bernie Sanders only. Global eligibility remains.
- Grassroots: global official AI protest organizations, hashtags and public
  search, including diverse positions. Operational watchlists remain private.

Use one study and a versioned registry. Review the evolving research question
periodically: technofeudalism versus humanity or simultaneous ontological
shock may become useful sensitising concepts, not assumed findings. Add
Chinese, French or Swedish only with a reviewed language scope. No speculative
new topics, manuscript edits, new jobs, or historical migrations.
