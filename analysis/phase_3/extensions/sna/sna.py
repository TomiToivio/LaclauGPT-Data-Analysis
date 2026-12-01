"""Social network analysis: observed relationships, after Harrison C. White."""

from pydantic import BaseModel, Field

from ..evidence import Evidence, extract

PROMPT = """Extract explicitly evidenced directed social ties between named actors.
Inspired by Harrison C. White, Identity and Control: distinguish identities
and observed relational contexts. Return actor, target, relation, evidence.
Use concrete relationship descriptions, e.g. replies to, cites, endorses,
criticizes, collaborates with. Mere co-occurrence, similar discourse or
inferred friendship is not a social tie. Do not invent network metrics."""


class Tie(BaseModel):
    actor: str = Field(min_length=1)
    target: str = Field(min_length=1)
    relation: str = Field(min_length=1)
    evidence: Evidence


def run(corpus: dict, analyze) -> list[dict]:
    return extract(analyze, PROMPT, corpus, Tie)
