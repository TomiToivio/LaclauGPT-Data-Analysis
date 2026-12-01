# The prompt is an instrument. Nobody has calibrated it.

## 1. What a stored analysis licenses

Phase 2 does keep provenance: every result carries `prompt_version`, `prompt_id`, `prompt_sha256`,
`prompt_path` (`step_1_discourse_analysis.py:75–78`), hashed at import from `system_prompt_v2.md`. That
answers which wording wrote it, but only while the wording exists. Nothing archives prompt text by
digest; edit `system_prompt_v2.md` in place and every stored hash dangles. The guard,
`test_prompt_documents.py`, asserts the digest appears in `PHASE_2_PROMPTS.md`, and both are
regenerated together: it passes on any wording. A sync check, not an identity anchor.

Phase 2 records no model. The output key set is fixed and tested — exactly `analysis`, `prompt_version`,
`evidence_modes`, `prompt_id`, `prompt_path`, `prompt_sha256` (test:138–145). Temperature 0.1 is hardcoded
and the 4,096-token cap a default (`inference.py:108`, `:47`). So a stored result cannot name its model,
and no cross-model claim can be carried: the models are unidentified.

Phase 1 is worse: `step_results` (`store.py:26–36`) has eight columns, none a prompt or a model.
`PHASE_1_PROMPTS.md` tells a reader to check a stored analysis against its prompt's digest. That is
impossible. The digest lives only in a batch report header (`prompt set digest: 6c404bc836b4`), and it
covers active *and proposed* prompts: editing a candidate changes it while changing no stored output.

Both stores use `PRIMARY KEY (project_id, source_id, step)` with `INSERT OR REPLACE`: re-running with v2
overwrites the v1 row. The comparison is not merely unrun; it is unarchivable.

From a stored analysis you therefore cannot claim that v2 beats v1, that the phase-1 candidate beats the
active prompts, that two models differ, or that a phase-1 record came from the approved wording. You can
claim a text came from the wording whose SHA-256 is X — if X still resolves.

Citation keys repeat the defect in miniature. `[OPR ch. 4]` can be attached to almost any claim; the only
mechanical check is that the prompt contains "[HSS]" and "[OPR]" (test:67–69). Nothing parses the output.
Eleven keys over twelve sections means a whitelist permits nearly every pairing, so the fix must be a
section→permitted-keys map plus a locatable span. `locate_quote` (`stages/evidence.py:73`) exists because
the project measured "35.2 % of sampled citations are paraphrase and 43.6 % cannot be located in the source
at all" (`evidence_policy.py:5–8`); it is not applied to theory keys.

## 2. Length is a confound, and it is not recorded

v2 is 264 lines, 15,688 characters, 2,157 words; v1 is 24 lines, 1,783 characters, 258 words — 8.4× the
instruction. The audit prints `chars` (`prompt_audit.py:207`); the documents print lines and characters;
no token count is recorded anywhere. Length is not measured in the unit that matters, and token counts
differ by tokenizer.

It is also delivered as a `user` content part in phase-1 media steps (`inference.py:95–106`) and as
`system` elsewhere (`:83–86`): the same block is not the same instruction across chat templates that fold
system into the first user turn.

The budget sharpens it. A 4,096-token cap is roughly 3,072 words over twelve mandatory sections — about
256 each — against 2,157 words of instruction, which is 0.70× the entire answer budget. A model that
complies more literally with twelve headings spends its answer on shape, not evidence, and compliance
varies by model. That is an interaction, not a fixed offset: a 264-line instruction set cannot be held
constant across models, because its effect is a function of each model's instruction-following. Any v1/v2
difference is therefore a difference between two packages — wording, length, format.

## 3. The smallest design that earns the sentence

Fix and record per row: model id, endpoint, temperature, max_tokens, replicate, `prompt_sha256`, and a
copy of the prompt at `prompts/archive/<sha256>.md`. New table keyed `(run_id, arm, item_id, replicate)`;
no overwrite. Vary one arm: v1 and v2, paired on identical items and identical phase-1 text. Declare the
estimand as "v2 as delivered versus v1 as delivered"; a length-matched control is a second experiment.

Score three things mechanically, one by a blind human: all twelve headings present and either substantive
or an explicit collapse line; every `[KEY ch. N]` permitted for its section; every span resolving through
`locate_quote`. The human marks only whether the central claim has a locatable support span.

Forty items, stratified text, image, video; two replicates per arm, since 0.1 still varies: 160
calls. Decide with a paired sign test on discordant items — at 14 discordant pairs, 12/14 in one
direction is p = 0.013. Pre-register the mechanical pass rate as primary; publish the disagreement list.

## 4. The strongest objection

It is scientism, the objection runs: v2's value is conceptual fidelity, and a rubric measures the rubric.
Half of that is right: the primary outcome is schema and citation resolvability, not quality in
general, and the human dimension is one blind judgement, not a score.

But the burden is not symmetrical. This repository asks to be cited: a key that cannot be wrong, attached
to output nobody checked, is a reliability defect whether or not "good analysis" is measurable. You do not
need a metric of Laclauian excellence to say a claim's licence is unverifiable. Forty items is also forty
more than zero, and the design publishes its n so anyone can enlarge it. The honest concession is
narrower than the objection: measurement can show whether v2 is reliably executed, not whether it is
theoretically right. That is the only sense in which "this prompt is better" can be said — and at present
it cannot be said at all.
