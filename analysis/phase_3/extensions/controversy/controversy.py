"""Controversy mapping: evidenced positions in a bounded sociotechnical dispute."""

from pydantic import BaseModel, Field

from ..evidence import Evidence, extract

PROMPT = """Following Venturini and Munk, Controversy Mapping: A Field Guide,
follow actors in public sociotechnical controversies without assuming a binary.
Extract specific contested issues, actors (including named nonhuman mediators),
claims and relations to the dispute. Return issue, actor, claim, relation,
evidence. Distinguish contested assertions from facts, and don't infer alliances,
importance, representativeness or absent positions. Empty results are valid."""


class Position(BaseModel):
    issue: str = Field(min_length=1)
    actor: str = Field(min_length=1)
    claim: str = Field(min_length=1)
    relation: str = Field(min_length=1)
    evidence: Evidence


def run(corpus: dict, analyze) -> list[dict]:
    return extract(analyze, PROMPT, corpus, Position)
