"""Optional analytical strategies: extensions that run *after* a finished core analysis.

A strategy answers one further research question about records the core has already analysed. It is
disabled by default, scoped to one project, read-only with respect to the corpus and the core outputs,
and it writes only its own provisional rows, each with the evidence, prompt, codebook and model that
produced it.

Shared behaviour lives here so that the seven strategy directories under `analytical_strategies/` stay
one readable file each:

    contract.py   result envelope, evidence rules
    settings.py   disabled-by-default configuration
    sources.py    read finished core results, build the bounded prompt input
    providers.py  Ollama (local/cloud) and Qwen Cloud adapters
    graphrag.py   optional read-only graph retrieval
    store.py      MongoDB (canonical) and SQLite (local) storage, CSV export
    runner.py     the one execution path all strategies share
    cli.py        the shared command line each entry point calls

Nothing in this package imports a strategy, and no strategy imports another: an optional extension
must not be able to fail the pipeline it is attached to.
"""

from __future__ import annotations

from .contract import (
    EvidenceError,
    EvidenceLink,
    StrategyOutput,
    StrategyResultEnvelope,
    validate_evidence,
)
from .runner import RunReport, StrategyDefinition, StrategyRunError, run
from .settings import StrategySettings, StrategySettingsError

__all__ = [
    "EvidenceError",
    "EvidenceLink",
    "RunReport",
    "StrategyDefinition",
    "StrategyOutput",
    "StrategyResultEnvelope",
    "StrategyRunError",
    "StrategySettings",
    "StrategySettingsError",
    "run",
    "validate_evidence",
]
