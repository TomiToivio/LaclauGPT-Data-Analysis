"""Small reviewable extraction with evidence anchored in Step 4."""

import json
import os
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from pydantic import Field

from multimodality.stage1_output import ActionItem, ActorItem, EntityItem, Strict


class Sign(Strict):
    surface: str = Field(min_length=1)
    meaning: str
    empty_candidate: bool
    floating_candidate: bool
    evidence: list[str] = Field(min_length=1)


class Affect(Strict):
    display: str
    target: str | None
    evidence: list[str] = Field(min_length=1)


class Extraction(Strict):
    actors: list[ActorItem]
    actions: list[ActionItem]
    entities: list[EntityItem]
    signs: list[Sign]
    affects: list[Affect]
    topics: list[str]
    limitations: list[str]


def norm(name):
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def match(surface, aliases):
    value = norm(surface)
    if not value:
        return None
    scores = {}
    for alias, identifier in aliases.items():
        key = norm(alias)
        score = SequenceMatcher(None, value, key).ratio()
        if score == 1 or (min(len(value), len(key)) >= 8 and score >= 0.92):
            scores[identifier] = max(scores.get(identifier, 0), score)
    ranked = sorted(scores, key=scores.get, reverse=True)
    if not ranked or len(ranked) > 1 and scores[ranked[0]] - scores[ranked[1]] < 0.05:
        return None
    best = ranked[0]
    return {"id": best, "review": scores[best] != 1, "score": scores[best]}


def finish(data, analysis):
    obj = Extraction.model_validate(data)
    ids = {a.actor_id for a in obj.actors}
    if len(ids) != len(obj.actors) or any(
        a.actor_id not in ids or a.affect_ids for a in obj.actions
    ):
        raise ValueError("Invalid actor or affect link")
    for item in [*obj.actors, *obj.actions, *obj.entities, *obj.signs, *obj.affects]:
        if any(not quote.strip() or quote not in analysis for quote in item.evidence):
            raise ValueError("Unlocated evidence")
    path = os.getenv("MSS_ALIASES")
    aliases = json.loads(Path(path).read_text(encoding="utf8")) if path else {}
    names = [a.label for a in obj.actors] + [e.surface for e in obj.entities]
    return {
        "schema_version": "mss-minimal/1",
        "analysis": analysis,
        **obj.model_dump(),
        "matches": {name: match(name, aliases) for name in names},
    }
