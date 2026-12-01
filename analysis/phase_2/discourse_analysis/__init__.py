"""Phase 2 — Laclauian discourse analysis (#675).

The core intellectual step of LaclauGPT. It reads the persisted phase-1
social-semiotic description and applies Laclau, Mouffe and Palonen to all
political material, without a populism gate or an ideology classifier.

The package is standalone: it imports no phase-1 or phase-3 module and takes
the model as an injected ``analyze(prompt, evidence) -> str`` callable.
"""

from .handoff import HandoffError, from_phase1
from .models import DiscourseResult, Phase1Handoff, StepResult, StepStatus
from .pipeline import run_phase_2
from .store import DiscourseStore

__all__ = [
    "DiscourseResult",
    "DiscourseStore",
    "HandoffError",
    "Phase1Handoff",
    "StepResult",
    "StepStatus",
    "from_phase1",
    "run_phase_2",
]
