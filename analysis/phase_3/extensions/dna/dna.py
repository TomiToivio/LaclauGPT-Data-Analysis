"""Discourse network analysis: actor–claim positions, after Leifeld."""

from typing import Literal

from pydantic import BaseModel, Field

from ..evidence import Evidence, extract

PROMPT = """Extract discourse network statements (Philip Leifeld):
one attributed actor, one specific claim, and the actor's explicit stance
(support, oppose, or uncertain). Do not attribute quoted opponents' views
to the speaker. Do not equate topic similarity with agreement.
Return fields actor, claim, stance, evidence. Never invent positions."""


class Statement(BaseModel):
    actor: str = Field(min_length=1)
    claim: str = Field(min_length=1)
    stance: Literal["support", "oppose", "uncertain"]
    evidence: Evidence


def run(corpus: dict, analyze) -> list[dict]:
    return extract(analyze, PROMPT, corpus, Statement)
