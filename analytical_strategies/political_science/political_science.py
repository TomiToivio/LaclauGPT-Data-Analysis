"""Political science: parties, institutions, policy positions and competition in one record.

The strategy applies a mainstream political-science reading to a record: which actors are named with
which institutional role, which policy positions are attributed, and which competition the text stages.
It is built for the parliamentary arena the EP24 case established and for prospective FI27 material,
where FI27 is a within-study Finnish arena of AI26 rather than a separate project — the strategy never
creates a project, and it reads only the project it is configured for.

Its discipline is the same as the other strategies': a role or a position that cannot be quoted is not
recorded. In particular the strategy does not infer party membership from a name, a handle or a
platform, because that inference is exactly the kind of silent merge that corrupts a party-level count.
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

ActorRole = Literal[
    "party",
    "government",
    "ministry",
    "parliament",
    "committee",
    "mp",
    "official",
    "expert",
    "civil_society",
    "company",
    "collective",
    "other",
]


class PoliticalActor(StrategyOutput):
    """An actor named in the record, with the role the record gives it."""

    name: str = Field(min_length=1)
    role: ActorRole = "other"
    #: The record's own designation (party name, ministry, title). Verbatim, not normalised.
    designation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class PolicyPosition(StrategyOutput):
    """A position attributed to an actor on an issue the record names."""

    issue: str = Field(min_length=1)
    position: str = Field(min_length=1)
    actor: str = ""
    #: ``stated`` = the actor's own account; ``reported`` = the record reports it; ``unattributed``.
    attribution: Literal["stated", "reported", "unattributed"] = "unattributed"
    evidence_ids: list[str] = Field(default_factory=list)


class Competition(StrategyOutput):
    """A competition the record stages between actors, and what it is over."""

    between: list[str] = Field(default_factory=list)
    over: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class PoliticalScienceOutput(StrategyOutput):
    """Actors, positions, institutions and competition for one record."""

    actors: list[PoliticalActor] = Field(default_factory=list)
    positions: list[PolicyPosition] = Field(default_factory=list)
    institutions: list[str] = Field(default_factory=list)
    competitions: list[Competition] = Field(default_factory=list)
    #: ``parliamentary``, ``electoral``, ``administrative``, ``media`` or ``unclear``.
    arena: Literal["parliamentary", "electoral", "administrative", "media", "unclear"] = "unclear"
    summary: str = ""


PROMPT = """You are a political-science research instrument working on Finnish and European AI policy
discourse. Read one record and describe its political content.

What to extract:
- `actors`: people and organisations the record names, with the role the record itself gives them. Use
  the designation verbatim in `designation` (party name, ministry, title) instead of normalising it.
- `positions`: policy positions attributed to an actor on a named issue, with the attribution mode.
- `institutions`: parliaments, committees, agencies, ministries, courts and international bodies the
  record treats as decision sites.
- `competitions`: electoral or policy competition the record stages between named actors, and what the
  competition is over.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every actor, position and competition.
2. Never infer party membership, coalition alignment or voting behaviour from a name, a handle, a
   platform or the core analysis summary. If the record does not say it, it is not recorded.
3. Do not evaluate whether a policy is good, feasible or popular.
4. Distinguish an actor's own stated position from a position the record reports without an account.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="political_science",
    version="0.1.0",
    title="Political science: actors, institutions, policy positions and competition",
    prompt=PROMPT,
    output_model=PoliticalScienceOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
