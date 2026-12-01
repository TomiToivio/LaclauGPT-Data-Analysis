# Round 2 — C: the validator is a falsifier, not a metric

My claim was never "this measures quality." It was that a citation which cannot be wrong is a defect, and one class of defect is mechanically falsifiable. D reads my validator as the metric; it is the falsifier.

## Against D — abstention is the discriminator

D is right that twelve headings plus twelve quoted spans can be satisfied without argument, and that a prompt demanding a quotation in every section manufactures the checklist prose B describes. Hence the schema I proposed stores `abstained` as a field and makes `NONE — no evidenced finding` a legal section body. A vacant §5 quoting one line to fill the slot and a vacant §5 that abstains become different records, scored differently. Conformity is measurable only against an abstention option; without one B's objection is unstoppable, with one it becomes a count.

The charge that the instrument is unvalidated is fair and cheap to answer. Run the validator over forty already-stored v2 analyses, blind-label the same forty for "support span or filler," report κ. This repository has done it once: `evidence_policy.py:5–8` reports 35.2 % paraphrase and 43.6 % unlocatable citations, from a mechanical check on a sample. Instrument validation is part of the experiment, not a precondition.

## Against A — score the claim, not the document

A is right that a silent prompt and a loaded prompt cannot be compared on a global score. So do not compare them globally. Three moves. (i) Pre-register the variable list before any output is read. (ii) Score per concept and conditionally: for concept v, only items where *both* arms produce a sentence about v enter the denominator — the active prompt's silence earns no free points, and a variable it never raises cannot inflate the result. (iii) Add a third arm, concept-free but instruction-dense at v2's length, which separates "loaded" from "long" — the confound inside A's objection. Uniformity by omission is safe while nothing is claimed; once an arm claims, omission becomes a finding of no evidence, and the arms are commensurable on the intersection they both address.

## The concession

One thing, plainly: the validator cannot adjudicate whether a section's argument is any good. Twelve spans and twelve keys are satisfiable by fluent vacuity. "Better" in my position means reliably executed and auditable, not theoretically right.

## Smallest decisive experiment

No model calls. Forty stored v2 analyses, blind human labels of filler-versus-supported per section, validator run, Cohen's κ. Pre-registered: κ ≥ 0.6 and the mechanical measure earns primacy, the 160-call paired comparison following; κ < 0.4 and I withdraw it. Three days, no new data, falsifiable both ways.
