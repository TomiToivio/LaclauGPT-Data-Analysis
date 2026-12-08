# AI26 arena metadata and the publication privacy boundary (#772)

This note fixes the Analysis side of the arena contract that Collection
introduced in `ai26-arena` 1.0.0 (#673).  It is a boundary note, not a new
theory of the actor: arena is **sampling provenance**, not identity, not
ideology, and not a licence to expose an ordinary person.

## Metadata shape

The existing scalar field is unchanged:

```yaml
arena: elites
```

That is the compatibility field.  A record may declare an evidenced overlap:

```yaml
arena: elites
arenas: [elites, parliamentary]
```

`arena` remains authoritative for older readers.  `arenas` is read when it is
present; the two are normalised together and de-duplicated.  `elite` is accepted
as the Collection 1.x spelling of `elites`.  Any other value, or an absent
value, becomes `unknown` — it is not guessed from a username, platform, badge or
hashtag.

Overlap does **not** authorise double counting.  It reports a declaration; the
study still has to choose a weighting or a primary arena for an aggregate.

## The three arenas

- `elites` — AI labs, researchers, entrepreneurs, intellectuals and adjacent
  movements.
- `grassroots` — mobilisation around labour, culture, surveillance,
  environment, data centres, safety and deployment resistance.
- `parliamentary` — parliamentary, electoral, government, party and policy
  discourse.

`unknown` is a valid value and fails closed.

## Relevance is a separate gate

Step 0 remains the corpus boundary.  It decides whether an item is relevant
before substantive analysis; a failed decision leaves the item pending and
retryable, never silently excluded.  Arena metadata does not replace that
decision, and a relevant item in a restricted arena is still analysed in the
restricted store.

The existing gate is unchanged by this issue.  See
[`AI26_STEP0_RELEVANCE_GATE.md`](AI26_STEP0_RELEVANCE_GATE.md).

## Publication projection

`ai26_arena_boundary.public_projection()` is the public boundary; the
`exporters.write_public_projection_jsonl()` writer is the corresponding file
output and is intentionally separate from the researcher bundle:

- an **evidenced public role** (`public_identity: public_role_only` with
  `role_evidence`) may retain canonical identity and quotations;
- an **ordinary or unknown role** is reduced to a pseudonymous
  `sha256:` record reference, its declared arenas, analysis/review status and
  the withholding reason.  No `source_url`, author/handle, title, text,
  quotation or nested evidence is copied.  Pseudonymization is not treated as
  a guarantee of anonymity: the restricted projection is aggregate-only and
  carries no free text or evidence from which a person could be reidentified;
- `public_projection()` never mutates the canonical record.  The restricted
  store keeps the exact source URL, native ids, author metadata, text, offsets
  and quotations for audit.

A bare `public_identity` assertion without evidence is not enough.  That is the
assertion the boundary exists to stop.  A producer-supplied `role: public`
assignment is treated as the separate role basis; `public_identity` alone is
only a display preference.

## What is not claimed

The helper does not classify a person, infer a role from a platform, or decide
whether an aggregate is politically representative.  It also does not rewrite
stored `arena` values: normalisation is read-side.

## Acceptance checks

`tests/test_issue_772_ai26_arena_boundary.py` covers scalar compatibility,
evidenced overlap, unknown fail-closed behaviour, public-role evidence, the
absence of searchable URLs/quotes from restricted projections, and the shared
contract declarations in `config/projects/ai26.yaml`,
`config/phase1/ai26.yaml` and `codebooks/public/ai26_v2.yaml`.

No TOMI-LOCKED step, prompt or semantic was modified.
