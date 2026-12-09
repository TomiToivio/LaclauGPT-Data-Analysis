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

import argparse
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.discourse_network import (  # noqa: E402
    DiscourseStatement,
    ValidationStatus,
    dna_actor_projection,
    dna_binary_actor_concept,
    dna_concept_projection,
)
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

def corpus_network(
    statements: list[DiscourseStatement],
    *,
    project_id: str,
    include_provisional: bool = False,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    """Project one authorized canonical statement corpus; never resolve identities by label.

    The caller must authorize and load the input locally. Scope checks here guard against
    accidentally combining exports, not against unauthorized filesystem access.
    Windows are half-open UTC intervals. Undated rows are excluded only for bounded runs.
    """
    if not project_id.strip() or any(s.project_id != project_id for s in statements):
        raise ValueError("all statements must belong to the explicit project")
    for bound in (start, end):
        if bound is not None and bound.utcoffset() is None:
            raise ValueError("window bounds require explicit timezone")
    if start is not None and end is not None and start >= end:
        raise ValueError("start must precede end")
    seen: set[tuple[str, str]] = set()
    rows: list[DiscourseStatement] = []
    excluded: dict[str, int] = defaultdict(int)
    for s in statements:
        key = (s.source_url, s.statement_id)
        if not s.source_url.strip() or not s.statement_id.strip():
            raise ValueError("source URL and statement ID are required")
        if key in seen:
            raise ValueError("duplicate source URL and statement ID; select one revision")
        seen.add(key)
        if s.validation_status == ValidationStatus.REJECTED:
            excluded["rejected"] += 1
        elif not include_provisional and s.validation_status not in (
            ValidationStatus.REVIEWED, ValidationStatus.VALIDATED,
        ):
            excluded["not_reviewed"] += 1
        elif s.timestamp is None and (start is not None or end is not None):
            excluded["undated"] += 1
        elif s.timestamp is not None and s.timestamp.utcoffset() is None:
            raise ValueError("statement timestamps require explicit timezone")
        elif s.timestamp is not None and (
            (start is not None and s.timestamp < start)
            or (end is not None and s.timestamp >= end)
        ):
            excluded["outside_window"] += 1
        elif s.abstained or s.agreement is None or s.stance.value not in ("support", "oppose"):
            excluded["uncoded"] += 1
        elif s.agreement != (s.stance.value == "support"):
            excluded["inconsistent_agreement"] += 1
        elif not s.actor_id.strip() or not s.concept_id.strip() or not s.evidence.quote.strip():
            excluded["missing_identity_or_evidence"] += 1
        else:
            rows.append(s)

    matrix = dna_binary_actor_concept(rows)
    affiliation = [
        {"actor_id": actor, "concept_id": concept,
         "support": counts[True], "oppose": counts[False]}
        for actor, concepts in sorted(matrix.items())
        for concept, counts in sorted(concepts.items())
    ]

    def edges(projection: dict[tuple[str, str], dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {"source": left, "target": right, **value}
            for (left, right), value in sorted(projection.items())
        ]

    return {
        "schema_version": "dna-corpus/1",
        "project_id": project_id,
        "method": "dna_binary_stacked",
        "review_policy": "include_provisional" if include_provisional else "reviewed_only",
        "start": start.astimezone(UTC).isoformat() if start else None,
        "end": end.astimezone(UTC).isoformat() if end else None,
        "coverage": {
            "input_statements": len(statements),
            "included_statements": len(rows),
            "included_sources": len({s.source_url for s in rows}),
            "undated_included": sum(s.timestamp is None for s in rows),
            "excluded": dict(sorted(excluded.items())),
        },
        "affiliation": affiliation,
        "actor_congruence": edges(dna_actor_projection(rows)),
        "actor_conflict": edges(dna_actor_projection(rows, conflict=True)),
        "concept_congruence": edges(dna_concept_projection(rows)),
        "concept_conflict": edges(dna_concept_projection(rows, conflict=True)),
        "statement_refs": [
            {"source_url": s.source_url, "statement_id": s.statement_id}
            for s in sorted(rows, key=lambda s: (s.source_url, s.statement_id))
        ],
        "limitations": [
            "Counts are statement counts, not population estimates.",
            "Agreement is not Laclaudian equivalence; conflict is not antagonism.",
            "Input identities and evidence must be independently reviewed.",
            "Reference DNA/rDNA executable parity has not been established.",
        ],
    }


def corpus_main(argv: list[str]) -> int:
    """Explicit offline subcommand: canonical JSONL in, JSON projection on stdout."""
    parser = argparse.ArgumentParser(description=corpus_main.__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--include-provisional", action="store_true")
    parser.add_argument("--start", type=datetime.fromisoformat)
    parser.add_argument("--end", type=datetime.fromisoformat)
    parser.add_argument("--window-days", type=int)
    args = parser.parse_args(argv)
    with args.input.open(encoding="utf-8") as handle:
        rows = [DiscourseStatement.model_validate_json(line) for line in handle if line.strip()]
    options = dict(project_id=args.project_id, include_provisional=args.include_provisional)
    result = corpus_network(rows, **options, start=args.start, end=args.end)
    if args.window_days is not None:
        if args.window_days < 1 or args.start is None or args.end is None:
            parser.error("--window-days requires a positive size and explicit start/end")
        width = timedelta(days=args.window_days)
        cursor = args.start.astimezone(UTC)
        end = args.end.astimezone(UTC)
        if (end - cursor) / width > 366:
            parser.error("at most 366 windows per invocation")
        windows = []
        while cursor < end:
            stop = min(cursor + width, end)
            windows.append(corpus_network(rows, **options, start=cursor, end=stop))
            cursor = stop
        result["windows"] = windows
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["corpus"]:
        raise SystemExit(corpus_main(sys.argv[2:]))
    raise SystemExit(main(STRATEGY, sys.argv[1:]))
