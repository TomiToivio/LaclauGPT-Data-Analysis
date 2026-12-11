"""The provenance-linked signifier dossier (#297, the seven lenses' first experiment).

The lenses are three research practices (computational social science, social data science, digital
humanities) and four candidate techniques (LLM structuralism, symbolic AI, cybernetics, systems theory).
This package implements **only the first experiment** the owner's comment specifies, as an optional Stage
3 strategy:

    a frozen sample of public, attributable passages -> three independent views over the same sample ->
    comparison on attributable precision, span traceability, abstention and novelty.

Three rules shape the code, and each is enforced rather than documented:

1. **A candidate is not evidence until it points at a span.** Every claim carries the exact character
   range of the passage it came from, and `Span` refuses to exist unless its text equals that slice. A
   model output that cannot be located in the source is rejected, not repaired.
2. **Abstention is a value.** Conflicting evidence, a missing attribution or an unverifiable span produces
   an explicit abstention with a stable reason. Silently dropping it would turn coverage into precision.
3. **Nothing is written back.** Views produce candidates and a comparison report; the canonical record is
   never touched, and this package has no pipeline dependency beyond the sample it is handed.

Deliberately absent: inference of endorsement from repetition, treatment of a repeated term as coalition
membership, and any claim that validating a graph edge makes it empirically true.
"""

from __future__ import annotations

from .compare import ViewScore, compare_views
from .lexical import concordance, contrasting_terms
from .llm import build_prompt, propose
from .model import Candidate, GoldSpan, Passage, Span, ViewResult
from .sample import FrozenSample, SampleError, freeze_sample, load_sample, write_sample
from .symbolic import validate

__all__ = [
    "Candidate",
    "GoldSpan",
    "Passage",
    "Span",
    "ViewResult",
    "ViewScore",
    "FrozenSample",
    "SampleError",
    "build_prompt",
    "compare_views",
    "concordance",
    "freeze_sample",
    "load_sample",
    "contrasting_terms",
    "propose",
    "validate",
    "write_sample",
]
