# Round 2 — D: the validator does not observe; it makes the absence reportable

## 1. A is right about what a check cannot do, and wrong about what that leaves

"A validator cannot create an observation that was never requested" is true and I never claimed otherwise. The division of labour is: the prompt asks, the exemplar shows where the boundary falls, the check tells you whether the answer arrived. A's three additions are prose, and nothing after them verifies that the model wrote salience, framing, or I/we/you/they. The failure A documents — "any text in the image" asking presence rather than function — survives A's replacement wording because a model under a 4,096-token cap with twelve mandatory sections drops the sixth item of a five-item list, silently. A validator cannot observe composition, but "no composition claim was made" is itself an observation — a negative one — and the one no prompt can record, because a prompt cannot know it failed.

Scope, honestly: `HEADING_MISSING` and `SECTION_NO_EVIDENCE` audit only slots the prompt created. A schema over a mute prompt formats silence. A's edits ship first, mine second; my smallest artefact is not the schema.

## 2. C is right, and calibration is cheaper than the baseline

C's stronger half is the baseline; I answer it below. The instrument claim is weaker than it looks, because two codes are decidable without a model: a heading string absent from the output; a four-word span that is not a whitespace-normalised substring of `source_text` or the phase-1 analysis. Both run over stored rows: no inference, no arm, no prompt edit. C's §3 primary outcome is exactly this: "all twelve headings present", "every span resolving through `locate_quote`". C asks me to validate the instrument by doing what C already prescribed. Per-code precision against forty human-labelled stored analyses is available today; the baseline arm is not, and C's `INSERT OR REPLACE` finding is why.

**Conceded:** without paired arms I cannot claim "compliance improved" — that sentence is C's, correctly, and I withdraw it. The validator yields a defect census per hundred sections, not an effect size: it measures that a licence is unresolvable, not that analysis is better.

## 3. First artefact

`analysis/phase_2/discourse_analysis/validator.py`, one code: `UNSUPPORTED_QUOTE`. Pure `check(analysis, *, source_text, phase1) -> Report`; every quoted span of ≥4 words must be a substring after collapsing whitespace and quote characters. `analysis/phase_2/tests/test_validator.py` proves it with four fixtures, no model call: a verbatim quote passes; "ministers pledged change" quoted as "the government promised reform" fails; a quote broken by a newline in the source passes; spans under four words are ignored. `pytest` on that file is the proof; the same function over stored rows is the census.
