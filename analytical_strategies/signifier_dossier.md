# Signifier dossier: the seven lenses' first experiment (#297)

> An optional Stage 3 strategy. **No locked Stage 0–2 prompt, schema, codebook or processing step is
> touched**, nothing is written back to canonical records, and no Hermes dependency is introduced. The
> pilot runs on public, attributable passages; EP24 is out of scope.

## What the owner's comment asks for

Seven lenses, each contributing one method rather than a new pipeline phase: computational social science
(Discourse Network Analysis), social data science (weighted log-odds), digital humanities (close–distant
reading loop), LLM structuralism (signifier dossier), symbolic AI (GOFAI rules and graph constraints),
cybernetics (feedback tracing), systems theory (second-order observation). The **first experiment** is a
provenance-linked signifier dossier: 30–50 public attributable passages on one Finnish parliamentary
controversy, humans annotate first, then three views run over the same frozen sample and are compared on
attributable precision, traceability to exact spans, abstentions and genuinely new interpretations.

## What this package implements

| module | view | what it does |
|---|---|---|
| `lexical.py` | **baseline** | exact-term concordance with spans over the original characters, plus smoothed log-odds between two comparable corpora |
| `llm.py` | **LLM-only** | provider injected (Ollama, cloud, or a test double); every candidate is checked against the passage before it is shown |
| `symbolic.py` | **LLM + symbolic** | traceability, attribution, self-relation and conflicting-counterpart constraints; it can only accept, reject or abstain |
| `compare.py` | — | the four measured quantities against a frozen human gold set |

## The three rules the code enforces

1. **A candidate is not evidence until it points at a span.** `Candidate.verify()` requires that the span
   lies inside the passage *and* that the span's text contains the signifier it claims. A model citing a
   real range of the wrong words has produced a citation that looks checkable and is not, which is worse
   than an obvious error.
2. **Abstention is a value, not a gap.** Missing attribution, a self-relation, or two incompatible
   counterparts in one passage produce an explicit abstention with a stable reason. Dropping them quietly
   would turn coverage into apparent precision.
3. **The comparison refuses single-number summaries.** Precision, recall, traceability, abstention rate,
   novelty and contradictions are reported separately, because a view that abstains on everything is
   trivially precise and a view that produces many novel candidates is producing a reviewer queue, not
   findings.

## What is deliberately not here

- **No endorsement inference.** A repeated term is not a coalition; the symbolic view will not accept a
  stance relation that the passage does not state.
- **No graph prose.** The comment's guardrail holds: "a graph that validates is well formed, not
  empirically true". This package produces candidates for review, not claims.
- **No model call in the package.** The provider is a parameter, so the run's provenance is the frozen
  sample, the prompt and the provider identity — all recorded by the caller.
- **No pooling.** Log-odds compare two comparable corpora; the module will happily compute across arenas,
  and the doc says why that number would be meaningless.

## Freezing the sample

The comparison is only valid if all three views meet the *same* data and the annotation was recorded
against it. `sample.py` enforces both:

```python
from laclaugpt_data_analysis.stage3.signifier_dossier import freeze_sample, write_sample, load_sample

sample = freeze_sample(rows, sample_id="ai26-fi-2026-12")   # 30-50 passages, speaker and URL required
write_sample(sample, "data/runtime/signifier-dossier/sample.json")
# later, in the comparison run:
sample = load_sample("data/runtime/signifier-dossier/sample.json")  # refuses if the file changed
```

Refused, not warned about: fewer than 30 or more than 50 passages (the comment's bound), a passage without
a speaker (an unattributed passage cannot support a claim about who articulated a signifier), a passage
without a URL (a reader cannot check it), a duplicate `passage_id`, and any edit to the file after freezing —
the digest is recomputed on load and a mismatch means the annotation met different data.

The digest is over a canonical serialisation (sorted keys, UTF-8, fixed separators), so the same rows freeze
to the same hash on any machine.

## Pilot protocol

1. Freeze 30–50 public, attributable passages (Finnish parliamentary controversy), with speaker, date and
   URL, through `freeze_sample` — it refuses a sample that is too small, too large, unattributed,
   unlinkable or duplicated, and its digest is what makes "the same sample" checkable later.
2. **Annotate before seeing model output**: for a common subset, record attribution, signifier, contrast or
   opposition, and the evidence span. Record disagreement rather than resolving it silently. Mark clear
   non-evidence as `negative`.
3. Set aside a comparison subset the annotators do not see twice.
4. Run the three views over the same frozen sample.
5. Produce the comparison record and read it as a trade-off table, not a leaderboard. Reviewer time per
   accepted candidate is the missing column and should be recorded by the reviewer.

## Wiring

```python
from laclaugpt_data_analysis.stage3.signifier_dossier import (
    concordance, compare_views, propose, validate,
)

gold = [...]                                  # human decisions, recorded first
lexical = concordance(passages, terms)
llm = propose(passages, provider, sample_id="ai26-fi-2026-12")
fused = validate(list(llm.candidates), passages)

record = compare_views(
    "ai26-fi-2026-12", passages, gold,
    [(lexical, True), (llm, False), (fused, False)],
)
# record["views"] -> per-view precision, recall, traceability, abstention, novelty, contradictions
```

`(view, True)` marks a view that built its own spans from the text; everything else is verified.

## Status

Implemented and tested (31 tests: 20 for the views and comparison, 11 for freezing, all on synthetic
fixtures — no network, no model). **Not yet run** on a real sample: the pilot needs the frozen passages and
the human annotation, which are the researcher's step and the whole reason the comparison is meaningful.
Everything up to that point is now executable: freeze, annotate, run three views, compare.
