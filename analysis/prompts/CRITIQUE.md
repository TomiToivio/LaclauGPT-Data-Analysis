# A critique of the phase 1, 2 and 3 system prompts

*Basis: the prompts as they exist in `development` at the time of writing — phase 1 active and candidate
wording, phase 2 v1 and v2, phase 3 (which has no prompt). Their digests are in the three companion documents.
The issue for all of this is #675.*

## 1. The criteria, stated before the judgement

A system prompt in this project is not a convenience wrapper. It is the instrument that produces the material
a researcher will later cite, so it can be judged on five things, and I will use only these:

1. **Fidelity.** Does it ask for the concepts the approved sources actually provide? A prompt that omits
   composition from an image description produces a corpus in which composition was never observed — and no
   amount of later analysis can recover it.
2. **Evidential discipline.** Does it distinguish what is in the item from what the analyst infers, and does it
   give the model a vocabulary for uncertainty rather than rewarding confident prose?
3. **Verifiability.** Can a reader of the output check the claim against the input? Citation keys that cannot
   be wrong are not evidence; they are decoration.
4. **Comparability.** Can two items, or two models, or two prompt versions be compared? An instrument that
   changes shape with each use cannot be calibrated.
5. **Boundary.** Does it stay inside its phase? Phase 1 describes, phase 2 interprets. A prompt that leaks
   Laclauian vocabulary into phase 1 makes phase 2's contribution unmeasurable.

## 2. Phase 1: three captioning prompts where the theory asks for an analysis

The active prompts are short — 312, 287 and 727 characters. Brevity is a virtue when the task is simple, and
the task here is not: it is to record what a multimodal item does socially, in concepts that were chosen
because they are analytically load-bearing.

### 2.1 Step 2 (image, `5ab4dc6d1f86`) omits the compositional half of the theory

The prompt asks for:

> "the people or groups visible and how they are shown, the setting, any text in the image, and the actions or
> events depicted"

That is a caption with a caution attached. Measured against Kress and van Leeuwen, the following are absent
from the instruction entirely: **composition, information value, salience, framing** (van Leeuwen's textual
function); **gaze, distance, angle, social relation** (interpersonal function); **colour, typography, clothing
as semiotic resource**; **modality as claimed credibility**; **intermodal relations between the written and the
visual**; **genre and style**. The candidate wording asks for all of them.

Why this is a measurement failure rather than a matter of taste: an item whose politics is carried by
composition — a leader photographed from below, an opposition placard at the edge of the frame, a logo given
the largest salience — produces a description in which none of those observations exist. Phase 2 then reads
that description and cannot find what was never written down. The corpus is not merely thinner; it is
*systematically* thinner along exactly the dimension the theory was chosen to capture.

### 2.2 Step 3 (video, `0177a1cc6f75`) records events but not how they are organised in time

The prompt asks for "who appears and how they are shown, the setting, any spoken or written words you can
identify, and the sequence of events". The honesty of *"you can identify"* is good and should be kept. But
there is no instruction to anchor observations to **time** ("at 00:12"), no **camera movement or editing**, no
**rhythm or tempo**, no **intermodal reinforcement or contradiction** (does the music agree with the speech?),
and no **performance or genre**. van Leeuwen's chapters 9–12 are about precisely these, and the video prompt is
the only place they could enter the record.

### 2.3 Step 4 (integrated, `7a91191a6704`) is the strongest of the three, and still under-specified

It does what the issue asks in spirit: representations, actors, events, claims, oppositions, metaphors, and
"explicitly political or ideological content, described faithfully and without interpreting it through a
theory". Three things are missing that the approved sources make central:

- **Enunciation and naming.** Nothing asks who speaks to whom, or how groups are *named* and *evaluated*
  (Moreno Barreneche's figurativisation and axiologisation). The prompt says "the actors and groups it names"
  — naming as identification, not naming as an evaluative act.
- **Boundaries and inclusion/exclusion.** The prompt asks for "oppositions", which is not the same concept: an
  opposition can be a contrast between two policies; a boundary is a construction of who belongs. Boundary-
  drawing is the concept phase 2 needs most, and it is the one phase 1 is least instructed to observe.
- **A provenance rule.** The evidence block labels `SOURCE TEXT`, `TRANSCRIPT`, `IMAGE DESCRIPTION`,
  `VIDEO DESCRIPTION`. The prompt never tells the model what those labels mean epistemically. A generated
  image description is a *secondary observation*, and nothing in the active prompt says so. The candidate
  wording does ("Treat generated media descriptions as secondary observations, not independent confirmation").

### 2.4 The perception/interpretation tension nobody has resolved

Step 2 ends: "Do not infer political positions, ideologies or the intentions of anyone shown." Step 4 asks for
"explicitly political or ideological content, described faithfully". These pull in opposite directions at the
layer where the information is lost first. If a keyframe shows a party logo and a slogan, step 2's instruction
does not forbid describing the logo — it asks for "any text in the image" — but the emphasis is on prohibition,
and a cautious model will under-report politically salient visual material. Phase 4 then inherits a
description with the politics sanded off.

The fix is not to relax the prohibition but to *split* it: describe political signifiers as visible objects and
legible words; do not attribute positions or intentions to the people shown. The candidate image prompt moves
in this direction ("Describe represented political identities, symbols, values and contrasts when evidenced")
but never states the split explicitly.

## 3. Phase 1 candidate prompts: right concepts, new costs

The candidate wording in `review_prompts.py` (COMMON + IMAGE + VIDEO + SYNTHESIS) is roughly five times longer
and closes most of the concept gaps above. It also introduces two costs that its authors should own:

- **Length without structure.** The candidate prompts are dense paragraphs. Nothing in them tells the model
  what shape the answer should take, so the output shape is whatever the model's prior is — different per
  model, per temperature, per item. That is bad for comparability, and it is the reason phase 2's v2 went the
  other way with numbered headings.
- **Enumeration invites tick-boxing.** "Describe how composition, framing, salience, colour, typography,
  clothing, gesture, gaze and distance make some elements prominent" is nine concepts in one sentence. A model
  under time pressure will produce nine short clauses whether or not the image supports them, and the reader
  cannot tell an observation from a completed checklist.

Both costs are fixable without abandoning the concepts: a required output shape (three or four headings) plus
an explicit instruction that a concept with no evidence is reported as *"not observable"* rather than described
in general terms.

## 4. Phase 2: v1 is a questionnaire, v2 is a specification, and neither is a method

### 4.1 What v2 gains, concretely

v2 (264 lines) is a serious document. Three of its moves are clearly right:

- **Fixed reference keys with chapters** ([HSS], [ES], [OPR], [EL], plus named secondary clarification), which
  makes attribution inspectable and stops the "some theorists say" sentence.
- **A vocabulary for absence**: *"not evidenced"*, *"tentative"*, *"not assessable"*, plus the instruction
  *"Do not confuse absence of evidence with evidence of absence"*. This is the single most valuable line in
  either phase, because it gives the model a legitimate way to say nothing.
- **Per-concept refusal rules**: section 5 refuses to call a vague term an empty signifier; section 6 refuses
  to treat conflict, disagreement or non-mention as antagonism or exclusion; section 9 refuses to infer
  society-wide sedimentation from one item. These are exactly the inferences a model makes by default.

### 4.2 Where v2 over-proceduralises

Twelve mandatory numbered sections is a report template, and a template produces its own kind of error: the
model fills all twelve. For a short news item, sections 5 (empty/floating signifiers), 9 (dislocation) and 10
(democratic plurality) will often have nothing to report, and the prompt's own honesty vocabulary then
generates twelve "not evidenced" statements. The reader learns nothing and the signal — the two or three
concepts the item actually instantiates — is buried.

A method is not a checklist of its concepts. Laclau and Mouffe's contribution is *relational*: an articulation
is a relation between elements that changes their meaning, and equivalence is defined against a frontier. v2
does ask for relations ("identify the elements involved, the meaning assigned to each through the relation"),
which is better than most operationalisations. But the twelve-section frame encourages a concept-by-concept
inventory rather than the reconstruction of one articulation.

### 4.3 Citations that cannot be wrong

The citation key is a genuine advance and a genuine risk. `[OPR ch. 4]` attached to a claim about demands is
plausible; the same key attached to a claim about affect is not, and nothing in the pipeline can tell the
difference. The prompt says a citation "supports the interpretive category, not the empirical claim" — correct,
but unenforced. The minimal fix is a validator: a map from section number to permitted reference keys, checked
mechanically against the output. That is cheap, testable, and it converts a decorative citation into a
falsifiable one.

### 4.4 What neither version handles: contradiction between modes

Phase 1 can produce a text and an image description that disagree — the acceptance tests construct exactly that
case. Phase 2's input rule says phase-1 descriptions are secondary observations, but no instruction tells it to
*report a conflict* when the text says one thing and the image description another. A discourse analysis that
silently averages two contradictory observations is not analysing an articulation; it is smoothing one.

## 5. Phase 3: the absence of a prompt is the correct state

`analysis/phase_3/extensions/` contains two documents and no code. That is right, and it should be said plainly
rather than left as an omission: Luhmann's systems theory, the Lacanian layer and controversy mapping are
different accounts of what meaning is, not extra vocabulary. A phase-3 prompt that blended them into a phase-2
record would produce a result nobody could attribute.

The risk is not that phase 3 is missing; it is that phase 3 arrives early, under pressure to show breadth. The
gate should be mechanical: phases 1 and 2 green with `analysis/phase_3` deleted entirely, and a phase-3 module
that writes its own records rather than appending fields to phase-2 ones.

## 6. Cross-cutting findings

**A. Phase 1 does not record which prompt produced a result.** Phase 2 stores `prompt_version`, `prompt_id`,
`prompt_sha256` and `prompt_path` with every analysis. Phase 1's step results store the analysis and the
language, and the digest exists only in the batch report. So a single stored phase-1 record cannot be tied to
its prompt — which is precisely the guarantee the issue asks for ("document model/prompt version"). This is an
asymmetry with a one-line fix (write the digest into the step output), and it is the most concrete defect I
found.

**B. No prompt change in this repository has ever been measured.** There are digests, a demo, an audit tool and
acceptance tests — none of which compare two prompts on the same items. So the honest status of the candidate
phase-1 wording is *proposed and reviewed*, not *better*. Any claim that it improves output is currently
unevidenced, and the project should either measure it or say so.

**C. Prompt length is an uncontrolled variable.** Phase 1 active is ~0.3k characters; phase 1 candidate ~4k;
phase 2 v2 ~13k. Every comparison between them confounds wording with length, and length changes behaviour.
The measurement design has to hold the model and the items fixed and vary one thing at a time — which the
repository's own discipline (one thing at a time) already implies.

**D. Negative instructions name what they forbid.** "Do not classify ideology, populism or discourse
formations" is necessary, but it is also the most likely place for the concept to enter the output: the phrase
is in context, and prohibition is weaker than absence. The structural answer is not to delete the prohibition
(it is a real constraint) but to validate the output for the forbidden vocabulary and to record a violation
rather than hope.

## 7. Recommendations, ranked by what they buy

*These are mine. Four agents argued the same material from different directions in [DEBATE.md](DEBATE.md); the
first three recommendations there and the first three here are the same items, reached independently, which is
the closest thing to agreement this material can produce.*

1. **Record the prompt digest in every phase-1 step result** (fixes A). One field, one test; makes the issue's
   provenance requirement true for phase 1 as it already is for phase 2.
2. **Add a citation-key validator for phase 2** (fixes 4.3). Section → permitted keys; mechanical; testable;
   turns attribution into a checkable claim.
3. **Split the perception/interpretation prohibition in step 2**, so political signifiers are described as
   visible objects while positions and intentions remain off-limits (fixes 2.4).
4. **Give the candidate phase-1 prompts an output shape** — three or four headings plus "not observable" — so
   the concepts are recorded without becoming a checklist (fixes 3).
5. **Allow v2's empty sections to collapse** into a single "concepts with no evidence in this item" line, so a
   short item does not generate twelve sections of refusal (fixes 4.2).
6. **Measure before adopting.** Fix model and items, vary one prompt, score against a rubric that includes
   *"did it report an absence honestly"* — and publish the count, not an impression (fixes B, C).

Each of these is small enough to be reviewed on its own, and each changes a claim the project can make. That is
the test I would apply to any prompt change here: not "is this better written", but "what can we now say that
we could not say before".
