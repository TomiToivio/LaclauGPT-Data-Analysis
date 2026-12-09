"""Controversy mapping: competing claims, actors, alliances and disagreements in one record.

Following Venturini and Munk's field guide, a controversy is mapped by following claims rather than by
classifying actors: who says what, with which material support, against whom, and what the record leaves
out. This strategy produces the *statement layer* of such a map from one record — claims with their
speakers, attested alliances and attested disagreements. It does not decide which side is right, and it
does not infer an alliance from a shared vocabulary.

The method note that defines the data requirements for the full cartography (including the relation
table and the feasibility criteria) sits beside this file.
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


class ControversyClaim(StrategyOutput):
    """One claim in the dispute, with who made it and how the record attributes it."""

    claim_id: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    actor: str = ""
    #: ``stated`` = the actor says it in their own voice; ``reported`` = the record reports that the
    #: actor says it; ``attributed`` = the record attributes it without a direct account.
    attribution: Literal["stated", "reported", "attributed", "unattributed"] = "unattributed"
    evidence_ids: list[str] = Field(default_factory=list)


class Alliance(StrategyOutput):
    """A connection the record states between two actors or claims."""

    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    basis: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class Disagreement(StrategyOutput):
    """A stated or explicitly staged opposition — not a difference of wording."""

    claim_a: str = Field(min_length=1)
    claim_b: str = Field(min_length=1)
    axis: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class ControversyOutput(StrategyOutput):
    """The statement layer of one controversy record."""

    question: str = ""
    claims: list[ControversyClaim] = Field(default_factory=list)
    alliances: list[Alliance] = Field(default_factory=list)
    disagreements: list[Disagreement] = Field(default_factory=list)
    #: Links the map needs but the record does not supply: the most useful field in the schema,
    #: because a controversy map that hides its gaps reads as complete.
    missing_links: list[str] = Field(default_factory=list)
    venues: list[str] = Field(default_factory=list)
    summary: str = ""


PROMPT = """You are a controversy-mapping research instrument. Read one record and extract the statement
layer of the dispute it stages.

What to produce:
- `question`: the dispute the record is about, stated as a question in one sentence.
- `claims`: statements that make a position about that question. For each, give the actor if the text
  names one, and mark how the record attributes it: `stated` (the actor's own words), `reported` (the
  record says the actor said it), `attributed` (attributed without a direct account), `unattributed`.
- `alliances`: connections the record states between actors or claims. Only what is stated.
- `disagreements`: oppositions the record states or explicitly stages. A difference of emphasis is not
  a disagreement.
- `missing_links`: what a reader would need to know that the record does not provide.
- `venues`: institutions, documents, platforms or events that the record presents as the setting.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every claim, alliance and disagreement.
2. Do not infer an alliance from shared vocabulary, a shared hashtag or a co-mention.
3. Do not decide which side is correct, better supported or more reasonable.
4. Do not attribute a claim to an actor the text does not name; use `unattributed` instead.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="controversy_mapping",
    version="0.1.0",
    title="Controversy mapping: the statement layer of a dispute",
    prompt=PROMPT,
    output_model=ControversyOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
