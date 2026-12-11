"""The LLM view, with the provider injected and its output checked before it is shown.

No model is called from this package: the caller passes a ``provider`` that takes a prompt and returns
candidates as plain dictionaries. That keeps the strategy runnable against Ollama, a cloud endpoint or a
test double without this module knowing which, and it keeps the experiment reproducible — the frozen
sample, the prompt and the provider identity are the run's provenance.

Everything the provider returns is validated against the passages before it becomes a candidate. A model
that answers fluently with invented offsets produces rejections, and the rejection count is part of the
comparison: an LLM view that is 90 % untraceable is a finding about the view, not a defect of the harness.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, cast

from .model import KIND, Candidate, Passage, Span, ViewResult

Provider = Callable[[str], Sequence[dict[str, Any]]]

PROMPT_HEADER = """You are assisting a discourse-theoretical pilot. For each passage, list observed
signifier relations. Rules:
- Quote only what the passage says. Every candidate needs passage_id, signifier, start, end, kind
  (context|contrast|opposition) and, for contrast or opposition, counterpart.
- start/end are character offsets into the passage text and must cover the words that evidence the
  candidate.
- If the passage does not evidence a relation, return nothing for it. Abstaining is expected.
- Repetition is not endorsement. Do not infer coalition, ideology or stance from a repeated term.
"""


def build_prompt(passages: Sequence[Passage]) -> str:
    lines = [PROMPT_HEADER, ""]
    for passage in passages:
        lines.append(f"[{passage.passage_id}] {passage.text}")
        lines.append("")
    return "\n".join(lines)


def propose(
    passages: Sequence[Passage],
    provider: Provider,
    *,
    sample_id: str = "",
) -> ViewResult:
    """Ask the provider for candidates, accept only those that point at a real span."""
    by_id = {passage.passage_id: passage for passage in passages}
    candidates: list[Candidate] = []
    rejected: list[tuple[str, str]] = []

    for raw in provider(build_prompt(passages)):
        try:
            candidate = Candidate(
                passage_id=str(raw["passage_id"]),
                signifier=str(raw["signifier"]),
                span=Span(start=int(raw["start"]), end=int(raw["end"])),
                kind=cast(KIND, raw.get("kind") or "context"),
                counterpart=str(raw.get("counterpart") or ""),
                note=str(raw.get("note") or ""),
            )
        except (KeyError, TypeError, ValueError) as exc:
            rejected.append((f"sample:{sample_id}", f"unparseable:{type(exc).__name__}"))
            continue
        reason = candidate.verify(by_id)
        if reason:
            rejected.append((f"{candidate.passage_id}:{candidate.signifier}", reason))
            continue
        candidates.append(candidate)

    return ViewResult(view="llm:proposals", candidates=tuple(candidates), rejected=tuple(rejected))
