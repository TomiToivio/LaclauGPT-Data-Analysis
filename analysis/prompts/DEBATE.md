# The prompt debate: four positions, two rounds, and what survived

*Four separate agents were given the same material — the prompt documents in this directory, the phase-1 and
phase-2 code, and issue #675 — and asked to argue one position each. They did not see each other's work in
round 1. In round 2 each received all four papers and had to answer the two strongest objections, concede one
thing, and name the observation that would make them abandon their position. This file records what they
argued, what held, and what I conclude as moderator.*

*Positions: **A** social-semiotic fidelity · **B** Laclauian fidelity · **C** measurement and reliability ·
**D** LLM behaviour and instruction design. Full papers: `round1_*.md`, `round2_*.md` (working copies; the
arguments are summarised here).*

**A note on provenance.** Three agents read the repository directly. One (D) could not find a checkout on its
host and argued from the same papers the others cite. I re-verified D's factual claims myself — the test name,
the `temperature: 0.1`, the word and negation counts — and they hold. No claim in this file rests on an
unverified number.

## 1. Round one

### A — the active phase-1 prompts are captions, not social semiotics

A's case is lexical and specific. Step 2 (`5ab4dc6d1f86`) asks for "the people or groups visible and how they
are shown, the setting, any text in the image, and the actions or events depicted" — participants, setting,
inscription, action. Kress's design and framing, van Leeuwen's composition, information value, salience and
framing, and the interpersonal function (gaze, distance, angle) are *named nowhere*. "How they are shown" is
four words carrying five concepts. Step 3 records a plot summary: no rhythm, tempo, transitions, editing,
camera movement, music or voice quality. Step 4's most specific instruction — "which oppositions, metaphors,
images and value-laden words do the work" — reduces axiologisation to lexis and "who evaluates whom" to
"value-laden words".

A's strongest move is turning this into a measurement claim rather than a matter of taste: each step returns
**one string**, step 5 splits it on headings the model invented, and phase 2 never sees the media. So a
meaning that was not written into step 2/3 prose is lost for good, and absence is unmarked — a clip with no
music and a captioner who did not listen produce the same record.

And its sharpest observation: `test_phase_1_no_populism_gate` passes **"because the prompt is silent about
every concept in the sources, not because it applies them evenly. Uniformity by omission is not universal
application."**

### B — v2 is the right theory in the wrong genre

B accepts the Laclauian vocabulary of v2 and attacks its form. Eleven of twelve sections open with an
imperative ("Identify…", "Examine…", "Analyze…") under a rule that demands four moves per concept — finding,
evidence, interpretation, citation — twelve times. Then v2 forbids most of the findings its own headings
request: §5 asks for "a signifier contested by rival political articulations" and two lines later says "Lack
of comparative evidence is not proof of floating status" — and a single item *is* one articulation, so it
cannot contain the rival. §9 asks for hegemonic articulation and then forbids inferring society-wide
sedimentation. Seven sections can legitimately resolve to nothing; only 1, 2 and 11 are inescapable. The
result is that "not evidenced" filler is manufactured by construction.

B also found a genuine inconsistency between document and code: METHODOLOGY §6 requires the pipeline to
produce `abstained: [chain of equivalence]` and to record the frontier as present/absent. **No such field
exists** — `DiscourseResult` holds `analysis: str` and `run()` rejects it only below 120 characters.

### C — nobody has calibrated the instrument

C's contribution is the one that changes what the project may claim. Phase 2 stores `prompt_sha256` but **no
model**; phase 1's `step_results` has eight columns and **neither prompt nor model**. Both stores overwrite by
`(project, source, step)` with `INSERT OR REPLACE`, so re-running v2 over v1 destroys the baseline the
comparison would need. From a stored analysis you therefore cannot claim that v2 beats v1, that the candidate
prompts beat the active ones, that two models differ, or that a phase-1 record came from the approved wording.

C also pointed at the project's own evidence that this class of problem is real: `stages/evidence.py` has
`locate_quote`, which exists because the pipeline measured **35.2 % of sampled citations as paraphrase and
43.6 % unlocatable** (`stages/evidence_policy.py:5–8`). That machinery is applied to *source quotes* and **not
to theory keys** — the keys are the one citation type nobody checks.

### D — the prompt is not a memo to a careful colleague

D counted: v2 is 2,157 words in ~216 sentences, ~40 carrying a negation, and "populis*" occurs **ten times**
in a document whose purpose is to forbid its classification. Density makes constraints compete, and the most
enumerable instruction wins. Three instructions D expects to fail:

1. **Phase 1's enumerated absences** — the concrete sentence "One keyframe cannot establish temporal
   sequences, audio, off-screen events" makes every image description close on missing sound and sequence,
   which phase 2 inherits as findings. D's fix is subtraction, because `step_5_postprocess` already holds
   `modes_unavailable`: do not ask a model to infer a value the caller has.
2. **v2's four-obligations-per-heading formula** — satisfiable with one quotation and one key, with "not
   evidenced" the cheapest completion of §5.
3. **The exclusion list that admits and forbids the same source** — `[GH]` Glynos and Howarth enters the
   citation key, four lines before the prompt excludes "the distinct social/political/fantasmatic logics
   framework of Glynos and Howarth". Same book, admitted and banned in one paragraph.

D also showed the existing boundary test is positional: `test_universal_lens_attribution_and_theory_boundary`
slices the prompt at `ANALYTICAL PROCEDURE AND REQUIRED REPORT` and checks only what follows, so a forbidden
term above the marker passes silently.

## 2. Round two: the cross-examination

**A** was asked how absence-marking survives D's density argument, and whether measurement is a precondition.
It conceded the wording — *"D is right that 'only where evidenced' is one clause inside 1,573 characters"* —
and answered structurally: each named slot must return **a source span or a stored empty resolution**, with
`locate_quote` run on the theory slots. It also identified an asymmetry that defeats D's subtraction argument
for step 4: the caller holds `modes_unavailable`, but **nobody holds the frontier** — there is no table of who
the addressee was — so silence is the arm in which "no frontier" and "not asked" are indistinguishable. On
measurement, A withdrew the two phase-1 *candidates* and kept only the lexical finding: the active prompts name
no salience, framing, gaze, distance or enunciation.

**B** was asked whether mandatory headings plus a one-word opt-out answer its objection. It conceded the
anchor and withdrew its own round-1 phrasing ("decide whether the item supports a finding") as uncheckable —
a validator cannot grep a judgement. But it refused the body: `NONE — no evidenced finding` is a prose string
that **a model which never opened the source would also write**. Its amendment: every `NONE` carries **the cue
it searched** ("no rival articulation named; one addressee"), which makes abstention testable. On C's
objection — that abstention-as-field requires a schema change to a store that destroys the baseline — B
answered that the overwrite already destroys it, so the objection is a **precedence constraint**, not a
refusal: C's run table must ship first.

**C** was asked whether its validator scores conformity rather than quality, and whether a silent-versus-loaded
comparison is an artefact. It retreated to a narrower and better claim: *"My claim was never 'this measures
quality.' It was that a citation which cannot be wrong is a defect, and one class of defect is mechanically
falsifiable."* The validator is a **falsifier of licences**, not a metric. Abstention is the discriminator:
with a legal `NONE`, a vacant §5 filled with one quoted line and a vacant §5 that abstains become different
records. On A's confound, C proposed **not scoring documents globally**: pre-register the variables, score only
items where both arms claim the concept, and add a length-matched, concept-free third arm.

**D** was asked whether a check can create an observation that was never requested, and whether its own
instrument is unvalidated. It conceded the first as a division of labour — *the prompt asks, the exemplar shows
where the boundary falls, the check tells you whether the answer arrived* — but pointed out that "no
composition claim was made" is itself an observation, a negative one that no prompt can record. On the second
it conceded the baseline half outright: without paired arms, "compliance improved" is unclaimable, replaced by
a **defect census per hundred sections**. Two codes (`HEADING_MISSING`, `UNSUPPORTED_QUOTE`) are decidable by
string arithmetic over already-stored rows, so their precision is measurable now — which is C's own primary
outcome.

## 3. What all four now accept

These are no longer contested, and I verified each in the code myself:

1. **Abstention must be a stored, checkable field** — not a sentence and not a hedge. B requires the searched
   cue inside it; C requires it as a discriminator; D requires it as a schema slot; A requires it as the
   alternative to a span.
2. **Theory citations must be mechanically checked** against a section → permitted-keys map. `locate_quote`
   already exists for source quotes; the asymmetry is indefensible.
3. **Phase 1 must record its prompt digest (and the model) per result.** Phase 2 records the digest; phase 1
   records neither, so the issue's own "document model/prompt version" requirement is unmet on the phase that
   produces the corpus.
4. **The store must stop overwriting before any comparison is run.** `INSERT OR REPLACE` on
   `(project, source, step)` makes a baseline unarchivable.
5. **No prompt here has ever been measured.** Adopting the candidate wording is currently a reviewed proposal,
   not an evidenced improvement — and every position converged on that once C stated it.

## 4. Where they still disagree

**Fault line 1 — do concept-laden prompts increase coverage or projection?** A says naming a concept is the
only way to record it; D says naming it makes the model find it. The settlement is not rhetorical: A's own
abandonment condition is *"candidate-arm slots projecting unsupported frontiers at scale"*, and D's is a
defect census. The same pilot answers both — count unsupported frontier claims per hundred items in each arm.

**Fault line 2 — is a passing validator evidence of anything?** B treats a `NONE` without a searched cue as
unfalsifiable; D accepts that and adds the cue. What remains open is whether a full twelve-section answer with
quotations is *analysis* or *format*. Neither side has a measure of argument quality, and both said so.

**Fault line 3 — how much measurement is enough?** C wants 40 stratified items, two replicates, two arms, and
κ on blind labels; D would ship one code now and count defects. These are not incompatible: the defect census
is the cheap instrument that makes the 40-item trial worth running.

## 5. Synthesis: what I would do, in order

Ranked by what each buys, with the test that would prove it landed. None of these requires a model call, and
each is reviewable on its own.

1. **Run table + prompt/model provenance** (`analysis/phase_2/.../store.py`, `analysis/phase_1/.../store.py`).
   Append-only runs keyed by `(project, source, step, run_id)`; every row carries `prompt_sha256` and `model`.
   *Proof:* rerunning a source twice leaves two rows, and a stored analysis can name its prompt and model.
2. **Citation-key validator** (`analysis/phase_2/discourse_analysis/validator.py`). Section → permitted keys,
   one code per violation, `--check` for CI, no new dependencies.
   *Proof:* a fixture per code, and one real analysis with an out-of-map key failing.
3. **`NONE` with a searched cue**, replacing the prose-only abstention and reconciling METHODOLOGY §6 with the
   record. *Proof:* a `NONE` without a cue fails validation; a `NONE` with one passes and is counted.
4. **Phase-1 step 2 split** — political signifiers described as visible objects, positions and intentions
   still forbidden — plus the mode inventory moved out of the prompt into the evidence block (D's subtraction).
   *Proof:* an image description of a party logo contains the logo and no attributed position.
5. **One A/B on a fixed corpus** — same model, same 40 items, active versus candidate phase-1 wording, scored
   on pre-registered variables including *"did it report an absence honestly"*, with a length-matched control
   arm. *Proof:* a published count, not an impression.

Items 1–3 are hygiene that any of the four positions would accept. Items 4–5 are where the disagreement
actually lives, and they should be decided by the pilot rather than by the argument.

## 6. What this debate did not decide

It did not adopt a prompt. The issue requires that the proposed wording be **reviewed before it replaces the
active prompts**, and that review is Tomi's. What the debate produced is narrower and more useful: a set of
claims about what the current system can and cannot support, and five changes whose value does not depend on
which position wins.
