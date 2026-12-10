from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Asset(Strict):
    sequence_position: int | None = Field(default=None, ge=1)
    duration_ms: int | None = Field(default=None, ge=0)
    id: str
    kind: Literal["metadata", "text", "transcript", "image", "audio", "video"]
    origin: str
    status: Literal["available", "not_supplied", "inaccessible", "failed"]


class Evidence(Strict):
    id: str
    asset_id: str
    kind: Literal[
        "metadata",
        "text",
        "speech",
        "sound",
        "video_interval",
        "image_region",
        "frame_request",
        "frame",
        "audio_anchor",
    ]
    locator: str
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    timing: Literal["supplied", "estimated", "measured", "unknown", "untimed"]
    description: str
    language: str | None = None
    speaker: str | None = None
    translation: str | None = None
    derived_from: list[str] = Field(default_factory=list)


class Observation(Strict):
    mode: str = Field(min_length=1)
    id: str
    text: str
    evidence_ids: list[str] = Field(min_length=1)


class Reading(Strict):
    id: str
    kind: Literal["social_semiotic", "multimodal_discourse"]
    claim: str
    observation_ids: list[str] = Field(min_length=1)
    alternative: str | None = None
    limitation: str | None = None


class Stage1Output(Strict):
    schema_version: Literal["stage1.multimodal/1"]
    analysis: str
    assets: list[Asset]
    evidence: list[Evidence]
    observations: list[Observation]
    readings: list[Reading]
    limitations: list[str]
    unmapped: list[str]


def validate_handoff(payload: dict, approved_analysis: str) -> Stage1Output:
    """Check links inside one revision before exporting the approved reading."""
    result = Stage1Output.model_validate(payload)
    if result.analysis != approved_analysis:
        raise ValueError("Approved analysis changed")
    items = [*result.assets, *result.evidence, *result.observations, *result.readings]
    if len({item.id for item in items if item.id.strip()}) != len(items):
        raise ValueError("Empty or duplicate ID")
    assets = {asset.id: asset for asset in result.assets}
    evidence = {item.id: item for item in result.evidence}
    observations = {item.id for item in result.observations}
    from graphlib import TopologicalSorter

    dependencies = TopologicalSorter()
    for item in result.evidence:
        asset = assets.get(item.asset_id)
        if asset is None or asset.status != "available" or not item.locator.strip():
            raise ValueError("Evidence needs a locator on an accessible asset")
        offsets = [t for t in (item.start_ms, item.end_ms) if t is not None]
        if item.timing in {"untimed", "unknown"} and offsets:
            raise ValueError("Unexpected time values")
        if item.timing not in {"untimed", "unknown"} and item.start_ms is None:
            raise ValueError("Missing start offset")
        if offsets != sorted(offsets) or any(
            asset.duration_ms is not None and t > asset.duration_ms for t in offsets
        ):
            raise ValueError("Invalid time range")
        if any(parent not in evidence for parent in item.derived_from):
            raise ValueError("Missing source evidence")
        if item.kind == "frame" and (
            item.timing != "measured"
            or not any(evidence[parent].kind == "frame_request" for parent in item.derived_from)
        ):
            raise ValueError("Extracted frame needs actual time and request")
        dependencies.add(item.id, *item.derived_from)
    dependencies.prepare()
    for observation in result.observations:
        if any(
            ref not in evidence or evidence[ref].kind == "frame_request"
            for ref in observation.evidence_ids
        ):
            raise ValueError("Observation needs accessible source evidence")
    for reading in result.readings:
        if not observations.issuperset(reading.observation_ids):
            raise ValueError("Reading references a missing observation")
    return result


# --------------------------------------------------------------------------- terminology (#228)
# Stage 1 no longer stops at description: it also extracts the vocabulary later stages consume.
# The JSON schema can require fields and evidence; only these models can check the relations
# *between* items — that an action has an actor, that a grassroots person is anonymised, that an
# empty-signifier candidate actually matched a codebook entry.


class SignifierItem(Strict):
    surface: str = Field(min_length=1)
    signified: str = Field(min_length=1)
    sign_type: Literal["symbol", "icon", "index"]
    modes: list[str] = Field(default_factory=list)
    text_convertible: bool
    codebook_entry_id: str | None = None
    empty_signifier_candidate: bool = False
    evidence: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _candidate_needs_a_match(self) -> "SignifierItem":
        if self.empty_signifier_candidate and not (
            self.text_convertible and self.codebook_entry_id
        ):
            raise ValueError(
                "an empty signifier candidate must be text-convertible and carry codebook_entry_id"
            )
        return self


class ActorItem(Strict):
    actor_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    actor_type: Literal["person", "organisation", "collective", "institution", "object", "unknown"]
    evidence: list[str] = Field(min_length=1)


class ActionItem(Strict):
    action_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    target: str | None = None
    affect_ids: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(min_length=1)


class AffectItem(Strict):
    affect_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    display: str = Field(min_length=1)
    evidence: list[str] = Field(min_length=1)


class PersonItem(Strict):
    person_id: str = Field(min_length=1)
    name: str | None = None
    role: str = Field(min_length=1)
    arena: Literal["parliamentary", "elite", "grassroots", "unknown"]
    anonymised: bool
    evidence: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def _grassroots_is_anonymised(self) -> "PersonItem":
        if self.arena == "grassroots" and not self.anonymised:
            raise ValueError("a grassroots participant must be anonymised")
        if self.anonymised and self.name:
            raise ValueError("an anonymised person carries no name")
        return self


class EntityItem(Strict):
    surface: str = Field(min_length=1)
    entity_type: Literal[
        "organisation", "location", "event", "product", "law", "institution", "other"
    ]
    evidence: list[str] = Field(min_length=1)


class Terminology(Strict):
    signifiers: list[SignifierItem] = Field(default_factory=list)
    actors: list[ActorItem] = Field(default_factory=list)
    actions: list[ActionItem] = Field(default_factory=list)
    affects: list[AffectItem] = Field(default_factory=list)
    persons: list[PersonItem] = Field(default_factory=list)
    entities: list[EntityItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _relations_resolve(self) -> "Terminology":
        actors = {item.actor_id for item in self.actors}
        affects = {item.affect_id for item in self.affects}
        for action in self.actions:
            if action.actor_id not in actors:
                raise ValueError(f"action {action.action_id} names an unknown actor")
            unknown = set(action.affect_ids) - affects
            if unknown:
                raise ValueError(
                    f"action {action.action_id} names unknown affects: {sorted(unknown)}"
                )
        for affect in self.affects:
            if affect.actor_id not in actors:
                raise ValueError(f"affect {affect.affect_id} names an unknown actor")
        ids = [item.action_id for item in self.actions] + [item.affect_id for item in self.affects]
        ids += [item.actor_id for item in self.actors] + [item.person_id for item in self.persons]
        if len(set(ids)) != len(ids):
            raise ValueError(
                "terminology ids must be unique across actors, actions, affects and persons"
            )
        return self


class Stage1OutputV2(Strict):
    """Stage 1 after #228: the description plus the terminology the later stages read."""

    schema_version: Literal["stage1.multimodal/2"]
    analysis: str
    assets: list[Asset]
    evidence: list[Evidence]
    observations: list[Observation]
    readings: list[Reading]
    terminology: Terminology
    limitations: list[str]
    unmapped: list[str]

    @model_validator(mode="before")
    @classmethod
    def _terminology_must_reference_evidence(cls, data):
        """Every terminology item cites evidence ids that exist in this revision."""
        if not isinstance(data, dict):
            return data
        known = {item.get("id") for item in data.get("evidence") or [] if isinstance(item, dict)}
        terminology = data.get("terminology") or {}
        for group in ("signifiers", "actors", "actions", "affects", "persons", "entities"):
            for item in terminology.get(group) or []:
                missing = set(item.get("evidence") or []) - known
                if missing:
                    raise ValueError(f"terminology item cites unknown evidence: {sorted(missing)}")
        return data
