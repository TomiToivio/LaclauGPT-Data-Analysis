"""Review-only EP24 interoperability extension; no runtime activation."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .stage1_description import Located, Stage1Description, validate_description

EntityLabel = Literal[
    "PERSON",
    "NORP",
    "FAC",
    "ORG",
    "GPE",
    "LOC",
    "PRODUCT",
    "EVENT",
    "WORK_OF_ART",
    "LAW",
    "LANGUAGE",
    "DATE",
    "TIME",
    "PERCENT",
    "MONEY",
    "QUANTITY",
    "ORDINAL",
    "CARDINAL",
]


class Entity(Located):
    label: EntityLabel
    description: str = Field(min_length=1)
    canonical_id: str | None = None
    stage0_mention_ids: list[str] = Field(default_factory=list)
    anonymous: bool = False


class EventLink(Located):
    event_id: str
    time_ids: list[str] = Field(default_factory=list)
    place_ids: list[str] = Field(default_factory=list)


class TargetedSentiment(Located):
    target_id: str
    polarity: Literal["positive", "negative", "neutral", "mixed", "unknown"]
    justification: str = Field(min_length=1)
    speaker_id: str | None = None


class Stage1NLP(Stage1Description):
    schema_version: Literal["stage1.description/2"] = "stage1.description/2"
    entities: list[Entity] = Field(default_factory=list)
    event_links: list[EventLink] = Field(default_factory=list)
    targeted_sentiments: list[TargetedSentiment] = Field(default_factory=list)


def validate_nlp(payload: dict, *, approved_stage0_ids: set[str], **base_context) -> Stage1NLP:
    result = Stage1NLP.model_validate(payload)
    base_payload = result.model_dump(exclude={"entities", "event_links", "targeted_sentiments"})
    base_payload["schema_version"] = "stage1.description/1"
    validate_description(base_payload, **base_context)
    evidence = {e.id for e in result.description.evidence if e.kind != "frame_request"}
    ids = {
        x.id
        for group in (
            result.description.assets,
            result.description.evidence,
            result.description.observations,
            result.description.readings,
            result.signifiers,
            result.actors,
            result.actions,
            result.persons,
            result.affects,
            result.sentiments,
        )
        for x in group
    }
    for item in [*result.entities, *result.event_links, *result.targeted_sentiments]:
        if not item.id.strip() or item.id in ids:
            raise ValueError("duplicate or empty ID")
        ids.add(item.id)
        if not set(item.evidence_ids) <= evidence:
            raise ValueError("unknown evidence")
    entities = {e.id: e for e in result.entities}
    for entity in result.entities:
        if not set(entity.stage0_mention_ids) <= approved_stage0_ids:
            raise ValueError("unknown Stage 0 mention")
        if entity.label == "PERSON":
            if entity.anonymous:
                if entity.canonical_id is not None:
                    raise ValueError("anonymous identity must not link")
            elif entity.canonical_id not in base_context["approved_public_person_ids"]:
                raise ValueError("unapproved public person")
        elif entity.canonical_id is not None and (
            entity.canonical_id not in base_context["approved_entity_ids"]
        ):
            raise ValueError("unapproved entity link")
    for link in result.event_links:
        if link.event_id not in entities or entities[link.event_id].label != "EVENT":
            raise ValueError("unknown event")
        if any(
            i not in entities or entities[i].label not in {"DATE", "TIME"} for i in link.time_ids
        ):
            raise ValueError("invalid event time")
        if any(
            i not in entities or entities[i].label not in {"FAC", "LOC", "GPE"}
            for i in link.place_ids
        ):
            raise ValueError("invalid event place")
    actors = {a.id for a in result.actors}
    targets = set(entities) | actors | {s.id for s in result.signifiers}
    for sentiment in result.targeted_sentiments:
        if sentiment.target_id not in targets:
            raise ValueError("unknown sentiment target")
        if sentiment.speaker_id is not None and sentiment.speaker_id not in actors:
            raise ValueError("unknown sentiment speaker")
    return result
