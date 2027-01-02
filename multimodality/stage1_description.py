"""Review-only minimal Stage 1 output (#859); existing v1 remains unchanged."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .stage1_output import Stage1Output, Strict, validate_handoff


class Located(Strict):
    id: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class SignifierCandidate(Located):
    codebook_id: str = Field(min_length=1)
    form: str = Field(min_length=1)
    form_kind: Literal["source_words", "nonverbal_description"]


class Actor(Located):
    kind: Literal["person", "group", "organization", "object", "other"]
    description: str = Field(min_length=1)


class Action(Located):
    kind: Literal["action", "event"]
    description: str = Field(min_length=1)
    status: Literal["depicted", "reported", "uncertain"]
    actor_id: str | None = None
    target_id: str | None = None


class Person(Located):
    public_identity_id: str = Field(min_length=1)
    actor_id: str | None = None


class Affect(Located):
    action_id: str
    actor_id: str
    cue: str = Field(min_length=1)
    emotion_candidate: str | None = None


class Sentiment(Located):
    polarity: Literal["positive", "neutral", "negative", "mixed", "unknown"]
    expression: str = Field(min_length=1)
    target_id: str | None = None


class Stage1Description(Strict):
    schema_version: Literal["stage1.description/1"] = "stage1.description/1"
    description: Stage1Output
    codebook_version: str = Field(min_length=1)
    signifiers: list[SignifierCandidate] = Field(default_factory=list)
    actors: list[Actor] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    persons: list[Person] = Field(default_factory=list)
    affects: list[Affect] = Field(default_factory=list)
    sentiments: list[Sentiment] = Field(default_factory=list)


def validate_description(
    payload: dict,
    *,
    approved_analysis: str,
    trusted_manifest: dict,
    codebook_version: str,
    approved_signifier_ids: set[str],
    approved_public_person_ids: set[str],
    approved_entity_ids: set[str],
) -> Stage1Description:
    result = Stage1Description.model_validate(payload)
    base = validate_handoff(result.description.model_dump(), approved_analysis)
    if set(trusted_manifest) != {"assets", "evidence"}:
        raise ValueError("invalid trusted manifest")
    for key in ("assets", "evidence"):
        if base.model_dump(mode="json")[key] != trusted_manifest[key]:
            raise ValueError("trusted manifest changed")
    if result.codebook_version != codebook_version:
        raise ValueError("codebook version mismatch")
    evidence = {e.id: e for e in base.evidence if e.kind != "frame_request"}
    ids = {x.id for x in [*base.assets, *base.evidence, *base.observations, *base.readings]}
    for item in [
        *result.signifiers,
        *result.actors,
        *result.actions,
        *result.persons,
        *result.affects,
        *result.sentiments,
    ]:
        if not item.id.strip() or item.id in ids:
            raise ValueError("duplicate or empty extraction ID")
        ids.add(item.id)
        if not set(item.evidence_ids) <= evidence.keys():
            raise ValueError("unresolved evidence")
    actors = {a.id: a for a in result.actors}
    actions = {a.id: a for a in result.actions}
    targets = set(actors) | approved_entity_ids
    for s in result.signifiers:
        if s.codebook_id not in approved_signifier_ids:
            raise ValueError("unapproved signifier")
        if s.form_kind == "source_words" and not any(
            s.form in evidence[e].description for e in s.evidence_ids
        ):
            raise ValueError("unlocated signifier quotation")
    for action in result.actions:
        if action.actor_id is not None and action.actor_id not in actors:
            raise ValueError("unknown actor")
        if action.target_id is not None and action.target_id not in targets:
            raise ValueError("unknown target")
    for person in result.persons:
        if person.public_identity_id not in approved_public_person_ids:
            raise ValueError("unapproved public person")
        if person.actor_id is not None and (
            person.actor_id not in actors or actors[person.actor_id].kind != "person"
        ):
            raise ValueError("invalid person actor")
    for affect in result.affects:
        action = actions.get(affect.action_id)
        if action is None or affect.actor_id not in actors or action.actor_id != affect.actor_id:
            raise ValueError("affect requires matching actor and action")
    for sentiment in result.sentiments:
        if sentiment.target_id is not None and sentiment.target_id not in targets:
            raise ValueError("unknown sentiment target")
    return result
