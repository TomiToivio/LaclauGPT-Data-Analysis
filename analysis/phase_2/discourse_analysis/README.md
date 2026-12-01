# Phase 2 — Laclauian discourse analysis (#675)

The second of three packages, and the intellectual point of the whole pipeline: this is where the Laclau goes
into LaclauGPT. It reads what Phase 1 persisted — the social semiotic analysis, the source text, the
transcript, the image and video descriptions — and produces a discourse-theoretical reading of the same item.

**Status: not implemented.** Phase 2 starts only after Phase 1 is stable. [METHODOLOGY.md](METHODOLOGY.md)
is the governing statement: the theory boundary, the page-cited vocabulary, the proposed prompts and the
acceptance criteria. No step file, store or CLI exists yet, and none should be added until that gate is met.

## What it consumes and produces

```text
in   Phase 1 output for one source_url
       social_semiotics.markdown   the human-readable analysis
       prepared.text/transcript    the source's own wording
       multimodal / video          described evidence, secondary

out  a discourse analysis, text only
       nodal points, floating signifiers, empty signifiers
       demands (democratic / popular)
       equivalential chains, the excluded element
       frontier present or absent, dominant logic
       an explicit `abstained` list
```

Text models only. Phase 2 must not import Phase 1's GPU, video or web stack, and must be able to run on a
machine where none of it is installed.

## The theory boundary

Laclau and Mouffe only. Lacan and Žižek, Luhmann, Fairclough, discursive psychology, Marchart, Smith and
Stavrakakis are **out of scope here** — see
[../phase_3/extensions/CANDIDATE_THEORY.md](../../phase_3/extensions/CANDIDATE_THEORY.md) for where they are
proposed instead. METHODOLOGY.md §1 records why each is excluded, with pages.

One consequence worth stating twice: Glynos and Howarth's *fantasmatic* logics are Lacanian
("predicated on the Lacanian category of enjoyment", 2007: 30), so Phase 2 takes their research procedure
(retroduction, social and political logics) and leaves the third logic to Phase 3.

## The universal political lens

We never ask "is this populism?". Populist reason is the general form of the political, so the apparatus is
applied to all political material, and an isolated demand with no equivalential articulation is analysed as
a democratic demand rather than dismissed. There is no populism field in any Phase 2 record.
See METHODOLOGY.md §4.

## See also

- [METHODOLOGY.md](METHODOLOGY.md) — theory boundary, references, vocabulary, proposed prompts, acceptance criteria
- [../../phase_1/social_semiotics/METHODOLOGY.md](../../phase_1/social_semiotics/METHODOLOGY.md) — the Phase 1 method whose output this reads
- [../../phase_3/extensions/CANDIDATE_THEORY.md](../../phase_3/extensions/CANDIDATE_THEORY.md) — the deferred theories
