# System prompts, their critique, and the debate about them

This directory holds the prompts that produce LaclauGPT's material, the analysis of what they do and fail to
do, and the record of a debate about their merits. It exists because a prompt is an instrument: it decides what
the corpus can contain.

| File | What it is |
| --- | --- |
| [PHASE_1_PROMPTS.md](PHASE_1_PROMPTS.md) | The three active social-semiotic prompts, verbatim, with digests; the longer candidate wording marked as **not active** |
| [PHASE_2_PROMPTS.md](PHASE_2_PROMPTS.md) | The active Laclauian prompt (v2, 264 lines) and the retained v1, verbatim |
| [PHASE_3_PROMPTS.md](PHASE_3_PROMPTS.md) | The four independently enabled Phase 3 draft prompts, verbatim with digests |
| [CRITIQUE.md](CRITIQUE.md) | A detailed critique of all of them against five stated criteria |
| [DEBATE.md](DEBATE.md) | Four positions argued by separate agents — semiotic fidelity, Laclauian fidelity, measurement, instruction design — with their exchanges and the synthesis |
| [debate/](debate/) | The eight papers the debate is built from: four opening positions, four cross-examination rebuttals, verbatim |
| [generate_prompt_docs.py](generate_prompt_docs.py) | Regenerates the three prompt documents from the code |

## The rule that keeps these documents true

The three quote documents are **generated**, not maintained by hand, and
`analysis/phase_1/tests/test_prompt_documents.py` recomputes every digest from the source. A prompt changed
without regenerating its document fails the test suite. That is the only reason to trust a quoted prompt two
years from now.

```bash
python analysis/prompts/generate_prompt_docs.py
python -m pytest analysis/phase_1/tests/test_prompt_documents.py
```

## What a digest means here

Twelve hex characters of the SHA-256 of the prompt text. Phase 2 stores the full digest with every analysis;
phase 1 currently records it only in the batch report — a gap identified in [CRITIQUE.md](CRITIQUE.md) §6A.
A stored analysis should always be readable against the wording that produced it, because prompts here are
versioned instruments and not incidental strings.
