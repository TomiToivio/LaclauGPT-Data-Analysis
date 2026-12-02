# Round 1 — Position D: the prompt is not a memo to a careful colleague

Phase 2's v2 prompt runs 2,157 words in 240 sentences; 39 (16%) carry a negation. Twelve headings carry 120-odd instructions — §7 packs 15 sentences into 152 words. That suits a reader who reads once, takes the governing rule and forgets the rest. A transformer attends to everything at once, weights recent and concrete tokens, and cannot rule that a preamble sentence outranks one in §5. Density makes it a competition, and the enumerable instruction wins. Three lose.

## Three highest-risk instructions

**1. Phase 1, candidate image prompt — the enumerated absences.** "One keyframe cannot establish temporal sequences, audio, off-screen events or the whole video's meaning" is the most concrete sentence in an 812-character prompt for one still; models reproduce concrete content. Predicted failure: every image description closes on sound, sequence or off-screen space — "the sequence of events is unknown; no audio could be assessed" — so a describable item gets described through its limits, and Phase 2 inherits those as findings. Fix by subtraction: `step_5_postprocess` already writes `modes_unavailable`; delete the enumeration and append `MODES NOT ACCESSIBLE: video, transcript` to the evidence block. Do not ask a model to infer a value the caller holds.

**2. Phase 2, the per-section formula.** "For each concept describe the finding, cite the source evidence, explain the theoretical interpretation and cite the appropriate fixed reference key and chapter": four obligations times twelve headings. It is satisfiable without analysis: one quotation and one key complete the format while asserting nothing, and "not evidenced" finishes §5 in six words. Predicted failure: twelve sections of near-equal length whatever the item supports (the instructions run 79–152 words each), densest in §5 and §6, where a cautious model is likeliest to refuse a finding. "Tentative" reads as a virtue, so it attaches to the strongest reading as readily as the weakest.

**3. Phase 2, the exclusion list and its contradiction.** "Specifically exclude Luhmann, Foucault, Koselleck, Žižek, Negri, Badiou...": six names, one line after `[GH]` Glynos and Howarth chs. 4–6 entered the key, four lines before the prompt excludes "the distinct social/political/fantasmatic logics framework of Glynos and Howarth". Same book, admitted and forbidden in one paragraph; told twice that [GH] is citable, the model cites it for a "social logic" in §9 — compliance, because the key licenses it. Negation also guarantees the vocabulary: "Do not treat populism as an ideology" is one of ten occurrences of "populis", so populism is the most-named concept in a document forbidding its classification. "This is not a populist articulation" is a classification performed under negation. Fix: drop [GH] from the key, replace the name list with "no theoretical vocabulary outside the key above", cut the populism paragraph to "Analyse every item with the same twelve sections."

## Numbered headings: for, with a different body

Keep them, mandatory: they are the only stable anchor a checker can use, omission is the dominant failure of a twelve-part request, and identical headings make 4,000 items comparable. But v2's headings are essay titles, not a schema — §7's title is followed by fifteen sentences, and nothing says what §7 must *contain*. In v2.1 each heading is one line — title, required fields — and each section has a legal short form: `NONE — no evidenced finding`. Hedging is the only cheap compliance on offer; a one-word opt-out is cheaper and measurable, and prohibitions belong in one five-line end block.

## The validator

`analysis/phase_2/discourse_analysis/validator.py`, standard library only, shaped like `phase_1/tools/prompt_audit.py`: a pure `check(analysis, *, source_text) -> Report`, a `Finding` dataclass, two severities (`violation` fails, `gap` records), `--check` for CI.

- `HEADING_MISSING` / `HEADING_ORDER` — the twelve titles from `PROMPT`, in order.
- `SECTION_NO_EVIDENCE` — §1–§9 each need a quoted span, `source evidence`, or a `\d+:\d{2}` timestamp.
- `UNSUPPORTED_QUOTE` — every quoted span of four or more words, whitespace-normalised, must be a substring of the source text or the Phase 1 analysis. The only check that catches invented evidence.
- `HEDGE_ONLY` — a section ≥50% hedge tokens, plus a per-analysis cap.
- `KEY_OUT_OF_MAP` — keys outside the eleven, `[GH]` outside §6, page numbers outside declared ranges.

Wire it as `step_1.run(..., check=True)`, findings stored beside `prompt_sha256` so a bad item is a record, not a silent pass. `analysis/phase_2/tests/test_validator.py` gets one clean analysis and one fixture per code: strings, no model call.

Existing tests stop at the prompt file: `test_universal_lens_attribution_and_theory_boundary` asserts `"fantasmatic" not in analytical` and passes because the word sits above the `ANALYTICAL PROCEDURE` split marker. True of a file, silent about behaviour.

## The strongest objection

Structure does not fix understanding. If the model cannot separate articulation from a topic list, a schema only formats the error, and a validator that greps headings and quotes rewards the conformity it claims to detect: twelve headings, twelve quoted spans, no argument. Correct — and it does not measure quality. It measures three silent, corpus-wide failure classes: invented quotations, dropped sections, hedge-only sections. Quality is carried by the exemplars. One good and one bad §5 — "this slogan is empty because it is vague" against "the name 'reform' carries wage, housing and pension demands against a single obstruction, evidenced at ..." — fixes the empty-signifier boundary better than 138 words of criteria: it shows where the line falls instead of naming it. A validator without exemplars is a conformity machine; with them, a floor.
