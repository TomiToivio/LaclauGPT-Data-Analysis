# AI26 Step 0: historical batch pilot (#597)

The former independent batch classifier is retired from operational use. The worker and
read-only batch audit now share the classifier in `ai26_relevance.py` and its versioned prompt.
See [AI26_STEP0_RELEVANCE.md](AI26_STEP0_RELEVANCE.md) for the current contract. The following
historical pilot used the former classifier, not the consolidated worker; its measurements
must not be interpreted as validation of the current implementation.

## Measured on Laskin, 2026-11-30

Environment, verified rather than assumed:

```
Ollama 0.40.17  (model card requires 0.40.9+)
model d3:4b, 5.8 GB, digest 2c571f91caf6…
GPU placement: GPU 0 had 324 MiB free (another tenant's job), so the gate ran on GPU 1 (32 GB free)
endpoint: /v1/systemone, choice question with two criteria
```

Pilot over 120 live AI26 records, dry run, no writes:

```
decided          120      failed 0
relevant          61
non_relevant      59
mean confidence   0.468
inconsistent       0      (choice always agreed with the highest probability)
needs_review      75      (62 % fell below the 0.60 confidence line)
time              31.1 s total, 0.26 s/item warm; ~9.5 s cold start (model load)
tokens            87,666 input
```

**The finding that matters is the confidence distribution.** Two thirds of the items were decided
with model confidence below 0.60, and the mean is 0.468 — barely above chance on a two-option
question. `d3:4b` is fast and it returns clean probabilities, but this sample does not support
treating its label as a trustworthy corpus boundary on its own. `needs_review` exists so that the
human audit the issue asks for starts from a ranked list instead of from 120 unmarked decisions.

Spot check of the decisions themselves (not a validated measurement, just the reviewer's eye on 24
items): X posts about Suleyman's essay, TESCREAL and an RSI rumour were included; Finnish posts about
a Russian missile found on a beach and Stubb's sabotage warnings were excluded; product spam was
excluded. One borderline inclusion was a book-promotion page ("Deceiving the Sky…") that the model
put in `relevant` at confidence 0.03 — a case `needs_review` would have caught.

**What is not measured, and must not be claimed:** precision and recall against a human-labelled
sample. That needs a reviewer to label a stratified set (Finnish/English × AI discourse / indirect
actor politics / excluded / borderline), which is Tomi's call on research time, not something the
agent can do honestly by grading its own outputs.

## Not done, deliberately

- **No decision has been applied to the live corpus** (`--apply` was not used) and
  `LACLAUGPT_STEP0_REQUIRED` is not set on the deployment. Enforcing a gate with the confidence
  distribution above would exclude roughly half the corpus on the strength of a model that is not
  yet validated; that decision belongs to the study owner.
- No change to EP24, no multimodal analysis, no cloud inference: the gate is local and text-only.
- Step 0 is not wired into the AUTHOR/DAY documents beyond the per-post decision it inherits
  (`author_day.eligibility` already reads `handoff.status`), so aggregation cannot erase a decision.
