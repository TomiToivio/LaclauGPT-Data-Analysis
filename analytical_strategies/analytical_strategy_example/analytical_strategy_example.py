"""Reference strategy: the smallest complete implementation of the optional-strategy pattern.

Copy this directory to start a new strategy. It does four things and nothing else: declares an
identity, declares a typed output, declares a prompt, and hands control to the shared runner. That is
deliberate — every strategy in this repository has to behave identically where behaviour is shared
(project scope, evidence checking, provenance, idempotency, failure isolation) and differently only
where the science differs (what is asked, what is coded).

Run it against a local JSONL export of synthetic records:

    python analytical_strategies/analytical_strategy_example/analytical_strategy_example.py \
        --settings analytical_strategies/analytical_strategy_example/settings.example.json \
        --records-jsonl <synthetic records.jsonl> --dry-run

The output model demonstrates the minimum a real strategy must carry: evidence links, limitations, and
at least one strategy-specific field. `evidence` and `limitations` come from the shared base and are
not optional there.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402


class Observation(StrategyOutput):
    """One observation of a record, with the span that supports it.

    ``distinction`` and ``indicated_side`` are examples of strategy-specific fields: the shared
    contract knows nothing about them, which is exactly right — the contract carries provenance and
    evidence, the strategy carries the theory.
    """

    distinction: str = ""
    indicated_side: str = ""
    inferred_opposite: str = ""
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty: str = ""


PROMPT = """You are an analytical instrument in a study of political discourse.

Task: describe how one communication draws a distinction, and which side of it the communication
indicates. Report only what the supplied text supports.

Rules:
- Quote verbatim from the supplied sections. Never translate, paraphrase or reconstruct a quotation.
- If the distinction cannot be recovered from the text, return empty fields and say so in
  `limitations`. An honest gap is a usable result; a plausible guess is not.
- `confidence` is your own uncalibrated estimate and is recorded as a self-report, not as evidence.
- Do not infer the author's intentions, and do not treat the core analysis summary as the source's own
  words when quoting.
"""

STRATEGY = StrategyDefinition(
    name="analytical_strategy_example",
    version="0.1.0",
    title="Reference implementation of an optional analytical strategy",
    prompt=PROMPT,
    output_model=Observation,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
