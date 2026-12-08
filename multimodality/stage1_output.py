from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
            or not any(
                evidence[parent].kind == "frame_request" for parent in item.derived_from
            )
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
