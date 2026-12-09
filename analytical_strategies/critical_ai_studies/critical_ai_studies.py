"""Critical AI Studies: the principal optional AI26 strategy.

Where the core pipeline asks what a record articulates, this strategy asks the questions critical AI
studies asks of that articulation: which conception of AI is being assumed, whose labour and whose
infrastructure the claim depends on, who is positioned as author and who as subject, and which
governance arrangement the text treats as settled. It codes evidence-linked, provisional readings — it
does not classify records into a taxonomy, and it does not grade them as correct or incorrect.

Two boundaries are enforced by construction rather than by instruction:

* every reading must point at a verbatim span of the record (checked by the shared runner), so an
  ideology label that cannot be traced back to wording is rejected;
* the strategy writes its own provisional rows and never touches core annotations, so a contested
  reading is an addition to the record, not a correction of the analysis.

The substantive literature is named in the README; the codebook is a sensitising instrument, not a
validated one, and says so.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402


class CriticalCoding(StrategyOutput):
    """One evidence-linked critical reading of one dimension of a record.

    A coding is a proposal with a traceable quotation behind it. ``dimension`` names which critical
    question it answers so that two codings with the same label are not read as one finding, and
    ``uncertainty`` carries the honest hedge the model is required to give when the text is thin.
    """

    dimension: Literal[
        "ideology",
        "political_economy",
        "data_colonialism",
        "labour",
        "infrastructure",
        "governance",
        "other",
    ]
    label: str = Field(min_length=1)
    description: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty: str = ""


class CriticalAIOutput(StrategyOutput):
    """What one record yields: readings, absences, and the actors the text positions."""

    codings: list[CriticalCoding] = Field(default_factory=list)
    #: What the text does not address. Recorded because a silence about labour or about
    #: infrastructure is a finding in this literature, not a gap in the analysis.
    silences: list[str] = Field(default_factory=list)
    positioned_actors: list[str] = Field(default_factory=list)
    summary: str = ""


PROMPT = """You are a critical AI studies research instrument working inside a Finnish AI-discourse
study. Your task is to code one record for the critical questions below, and to trace every coding to
the exact wording that supports it.

Code only these dimensions, and only when the text supports a reading:
- ideology: the conception of AI, technology, progress or competition the text assumes or asserts.
- political_economy: who gains, who bears cost or risk, and how value is said to be produced.
- data_colonialism: extraction of data, attention or labour from a positioned periphery, if present.
- labour: work, deskilling, augmentation, replacement, or the absence of any of these.
- infrastructure: computation, energy, data centres, platforms, supply chains and their owners.
- governance: regulation, sovereignty, safety regimes, and which arrangement the text treats as settled.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections. Never paraphrase, translate or reconstruct a quotation.
2. A coding with no quotation is not a coding: put the observation in `silences` instead of inventing
   support.
3. Do not infer the author's intentions, party affiliation or biography. Code what is written.
4. Do not treat the CORE ANALYSIS SUMMARY as the source's own words. It is the core pipeline's reading
   and may be cited only under stage `core.analysis.summary`.
5. `confidence` is your own uncalibrated estimate. Use `uncertainty` to say what would change the
   reading.
6. Do not label a record as belonging to a political camp. This study codes discourse, not identities.
"""

STRATEGY = StrategyDefinition(
    name="critical_ai_studies",
    version="0.1.0",
    title="Critical AI studies: evidence-linked critical coding of AI discourse",
    prompt=PROMPT,
    output_model=CriticalAIOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
