"""Discourse Network Analysis: attributed statements, then deterministic measures.

Leifeld's method rests on a small, well-defined unit: a speaker, a consistently formulated proposition, a
stance on it, and a point in time. Everything else — actor–concept affiliation, congruence, conflict — is
computed from that table. This strategy produces the table from one record and computes the measures
mechanically, so a reader can separate what the model extracted from what the arithmetic found.

The split matters. A statement is an extraction and may be wrong; a degree count over extracted
statements is arithmetic and cannot be wrong, only misconceived. The output keeps the two apart
(`statements` vs `measures`) instead of presenting a network as if the model had measured it.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.strategies import StrategyDefinition, StrategyOutput  # noqa: E402
from laclaugpt_data_analysis.strategies.cli import main  # noqa: E402

Stance = Literal["support", "oppose", "neutral", "unclear"]


class Statement(StrategyOutput):
    """One attributed statement: who, about what, with which stance."""

    statement_id: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    concept: str = Field(min_length=1)
    stance: Stance = "unclear"
    #: The record's own date for the statement, when it gives one. Never invented from collection time.
    stated_at: str = ""
    evidence_ids: list[str] = Field(default_factory=list)


class DiscourseNetworkOutput(StrategyOutput):
    """The statement table, the actors and concepts it names, and the arithmetic over it."""

    statements: list[Statement] = Field(default_factory=list)
    actors: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    measures: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""


def measures(statements: list[Statement]) -> dict[str, Any]:
    """Deterministic description of a statement table.

    Deliberately simple and fully determined by the input: counts per actor and per concept, the stance
    distribution, and the agreeing/conflicting actor pairs that share a concept. No clustering, no
    thresholds, no normalisation — those are analysis decisions, not bookkeeping.
    """
    actors: dict[str, int] = defaultdict(int)
    concepts: dict[str, int] = defaultdict(int)
    stances: dict[str, int] = defaultdict(int)
    by_concept: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for statement in statements:
        actors[statement.actor] += 1
        concepts[statement.concept] += 1
        stances[statement.stance] += 1
        by_concept[statement.concept][statement.stance].add(statement.actor)

    agreeing: list[list[str]] = []
    conflicting: list[list[str]] = []
    for concept, per_stance in sorted(by_concept.items()):
        for stance in ("support", "oppose", "neutral"):
            for left, right in combinations(sorted(per_stance.get(stance, set())), 2):
                agreeing.append([left, right, concept, stance])
        for left in sorted(per_stance.get("support", set())):
            for right in sorted(per_stance.get("oppose", set())):
                conflicting.append([left, right, concept])

    return {
        "statements": len(statements),
        "actors": dict(sorted(actors.items())),
        "concepts": dict(sorted(concepts.items())),
        "stances": dict(sorted(stances.items())),
        "agreement_pairs": agreeing,
        "conflict_pairs": conflicting,
        "computed": "deterministic; derived only from the statements above",
    }


def finalise(output: StrategyOutput) -> StrategyOutput:
    """Fill the derived fields from the statements, overriding anything the model wrote there."""
    if not isinstance(output, DiscourseNetworkOutput):
        raise TypeError("discourse_network_analysis postprocess expects DiscourseNetworkOutput")
    return output.model_copy(
        update={
            "actors": sorted({statement.actor for statement in output.statements}),
            "concepts": sorted({statement.concept for statement in output.statements}),
            "measures": measures(output.statements),
        }
    )


PROMPT = """You are a Discourse Network Analysis research instrument. Read one record and extract the
statement table it supports.

A statement has exactly these parts:
- `actor`: the speaker the record names or clearly designates. Do not create actors from pronouns.
- `concept`: the proposition or policy idea the speaker takes a position on, phrased consistently and
  briefly. Reuse the same concept wording across statements when the record does.
- `stance`: `support`, `oppose`, `neutral`, or `unclear` when the record does not settle it. `unclear`
  is the correct answer more often than it feels; a wrongly resolved stance corrupts every later tie.
- `stated_at`: the date the record gives for the statement, if any. Never use collection time.

Rules that are not negotiable:
1. Quote verbatim from SOURCE sections for every statement.
2. One statement per speaker–concept–stance combination; do not duplicate for emphasis.
3. Never infer a stance from tone, from the author's known politics, or from the platform.
4. Leave `actors` and `concepts` empty; the pipeline derives them from your statements.
5. Leave `measures` empty; it is computed deterministically from your statements afterwards.
6. The CORE ANALYSIS SUMMARY is the core pipeline's reading; cite it only under
   `core.analysis.summary`.
"""

STRATEGY = StrategyDefinition(
    name="discourse_network_analysis",
    version="0.1.0",
    title="Discourse Network Analysis: attributed statements and deterministic measures",
    prompt=PROMPT,
    output_model=DiscourseNetworkOutput,
    settings_path=Path(__file__).with_name("settings.example.json"),
    codebook_path=Path(__file__).with_name("codebook.json"),
    postprocess=finalise,
)

if __name__ == "__main__":
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
