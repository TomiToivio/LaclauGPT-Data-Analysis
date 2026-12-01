"""Phase 1 — social semiotics (#675).

Five steps that turn one source item into a human-readable social-semiotic description:

    preprocess → multimodal_analysis → video_analysis → social_semiotics → postprocess

The package is deliberately small and standalone: it imports no legacy pipeline module, writes to its own
SQLite store, and takes the model as an injected callable. Phase 2 (Laclauian discourse analysis) reads this
package's output; it is not implemented here.

Read `README.md` in this directory for the contract, the skip rules and how to run it.
"""

from .models import STEPS, Phase1Result, SourceItem, StepResult, StepStatus
from .pipeline import run_phase_1
from .store import Phase1Store

__all__ = [
    "STEPS",
    "Phase1Result",
    "Phase1Store",
    "SourceItem",
    "StepResult",
    "StepStatus",
    "run_phase_1",
]
