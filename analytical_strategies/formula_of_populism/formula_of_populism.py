"""Emilia Palonen's Formula of Populism as an optional Phase 3 analytical strategy.

The strategy applies the formal, discourse-theoretical reading of populism developed by Emilia
Palonen (with the Helsinki school's understanding of politics as contingency): populism as a
*form* — a thin-centred articulation of "the people" against an establishment — rather than a
positive ideology or a party label. It belongs to Phase 3 because it is one reading among several:
the core Phase 2 Laclau/Mouffe analysis stays Laclau's own populist logic, and this strategy adds
Palonen's operationalisation of the people/frontier formula on top of a finished core analysis.

The same evidence discipline as every other strategy applies: a claim that cannot be quoted
verbatim from the record is not recorded. The strategy never infers electoral alignment, party
membership or "populist party" labels from a name, a handle or a platform.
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

PeopleConstruction = Literal["the_people", "the_elite", "the_other", "the_nation", "unclear"]


class PeopleReference(StrategyOutput):
    """One construction of 'the people' or its counterpart in the record, with the frontier it draws."""

    reference: str = Field(min_length=1)
    construction: PeopleConstruction = "unclear"
    #: Verbatim pole of the frontier as the record stages it ("the people" side).
    pole: str = ""
    #: Verbatim counterpart the frontier excludes, when the record names one.
    counterpart: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class PopulismFormula(StrategyOutput):
    """The Formula of Populism reading for one record: who appeals to whom, over what frontier."""

    people_references: list[PeopleReference] = Field(default_factory=list)
    #: Who is staged as speaking for the people (an actor the record names).
    popular_actor: str = ""
    #: What the record says the people want, quoted from the record when present.
    claimed_demand: str = ""
    #: Whether the record frames a frontier between people and elite at all.
    frontier_present: bool = False
    summary: str = ""


PROMPT = """You are a discourse-analytical research instrument using Emilia Palonen's Formula of
Populism to read one record. Palonen treats populism as a form of political articulation, not an
ideology: it works by constructing "the people" as a unified subject and opposing it to an
establishment, so a text is populist to the degree that it stages that frontier.

What to extract:
- `people_references`: every construction of "the people" (the nation, the common people, "us") and of
  its counterpart (the elite, "them", institutions, the establishment), with the verbatim pole and
  counterpart the record actually uses.
- `popular_actor`: the actor the record presents as speaking for the people, when one is named.
- `claimed_demand`: the demand attributed to the people, quoted from the record when present.
- `frontier_present`: whether the record draws a people-versus-elite frontier at all.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every reference, pole, counterpart and demand.
2. Never infer party membership, electoral alignment or a "populist party" label from a name, a
   handle, a platform or the core analysis summary. If the record does not say it, it is not recorded.
3. The label "populist" is applied from the form, not from the speaker's identity: an institutional
   actor can stage a people/elite frontier, and a "populist" party label in the text is one datum,
   not evidence of the form.
4. Do not evaluate whether the framing is true, fair or desirable.
5. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`."""

STRATEGY = StrategyDefinition(
    name="formula_of_populism",
    version="0.1.0",
    title="Palonen Formula of Populism: people/elite frontier and the popular subject",
    prompt=PROMPT,
    output_model=PopulismFormula,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
