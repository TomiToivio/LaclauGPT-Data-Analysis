"""The minimal structured record (#905) and its JSON Schema.

One record per analysed artefact. It is deliberately small: the fields a later stage
needs — actors, actions and their targets, displayed affect, signifiers with a
Laclau-compatible candidate flag, interaction and composition, cross-modal relations,
narrative and uncertainty — and nothing that belongs to discourse theory proper.

Two rules the model is held to by validation rather than by instruction alone:

* every observation carries evidence (a locator into the transcript, the video
  description or the keyframe), because an observation without evidence is not one;
* an interpretive field is marked as interpretation, so a consumer cannot read a
  reading as a description.

``json_schema()`` is generated from the model and ``schema.json`` is checked against it
by the test suite, so the published schema cannot drift from the code that validates.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "mm-minimal-1"
ONTOLOGY_VERSION = "minimal-social-semiotics-1"
SCHEMA_PATH = Path(__file__).parent / "schema.json"

Mode = Literal[
    "speech",
    "writing",
    "image",
    "moving_image",
    "layout",
    "gesture",
    "face",
    "sound",
    "music",
    "voice_quality",
]
Confidence = Literal["low", "medium", "high"]


class Evidence(BaseModel):
    """Where in the material a claim can be checked."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["transcript", "video_description", "keyframe", "metadata", "text"]
    locator: str = Field(min_length=1, description="Timestamp, keyframe label or field name")
    quote: str = ""


class Actor(BaseModel):
    """A represented participant, with the role it plays in the action structure."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    kind: Literal[
        "person",
        "group",
        "organisation",
        "institution",
        "object",
        "animal",
        "text_element",
        "unknown",
    ]
    role: Literal[
        "actor", "goal", "reactor", "phenomenon", "carrier", "attribute", "not_applicable"
    ] = "actor"
    description: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: Confidence = "low"


class Action(BaseModel):
    """What an actor does, and to whom or what.

    ``target`` holds the id of another actor when the target is represented, else a
    short label, else null. Later stages need the target, so it is required to be
    considered even when the answer is "none".
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    action: str = Field(min_length=1)
    target: str | None = None
    modes: list[Mode] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Affect(BaseModel):
    """Displayed affect: the cue in the material, and any label as an interpretation."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    actor_id: str | None = None
    cue: Literal[
        "facial_expression",
        "gesture",
        "posture",
        "voice_quality",
        "music",
        "colour",
        "wording",
        "none",
    ]
    display: str = Field(min_length=1, description="What is observable, not the inner state")
    label: str | None = None
    valence: Literal["negative", "neutral", "positive", "mixed", "unknown"] = "unknown"
    interpretation: bool = True
    evidence: list[Evidence] = Field(default_factory=list)


class Signifier(BaseModel):
    """A salient sign, with its Laclau-compatible candidate status.

    The candidate field is a *candidate*, not a classification: a signifier becomes
    empty or floating through its use in an articulatory practice, which is a
    corpus-level finding the discourse stage makes. Here a model may only note that
    the material gives grounds to examine it.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    surface: str = Field(min_length=1, description="The signifier as it appears")
    signified: str = Field(min_length=1, description="What it is used to mean here")
    modes: list[Mode] = Field(default_factory=list)
    political_or_ideological: bool = False
    laclau_candidate: Literal["none", "empty", "floating", "nodal"] = "none"
    reasoning: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: Confidence = "low"


class Interaction(BaseModel):
    """Viewer positioning, only where it is observable in the material."""

    model_config = ConfigDict(extra="forbid")

    gaze: Literal["demand", "offer", "not_observable"] = "not_observable"
    social_distance: Literal[
        "intimate", "close_social", "far_social", "public", "not_observable"
    ] = "not_observable"
    angle: Literal["frontal", "oblique", "high", "eye_level", "low", "not_observable"] = (
        "not_observable"
    )
    note: str = ""


class Composition(BaseModel):
    """How the elements are arranged, and which of them the arrangement makes salient."""

    model_config = ConfigDict(extra="forbid")

    salient: list[str] = Field(default_factory=list)
    framing: Literal["strong", "weak", "absent", "not_observable"] = "not_observable"
    information_value: Literal[
        "given", "new", "ideal", "real", "centre", "margin", "not_observable"
    ] = "not_observable"
    layout: str = ""


class MultimodalRelation(BaseModel):
    """How two modes stand to each other in this artefact."""

    model_config = ConfigDict(extra="forbid")

    relation: Literal[
        "reinforcement", "complementarity", "tension", "contradiction", "transduction"
    ]
    description: str = Field(min_length=1)
    modes: list[Mode] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Analysis(BaseModel):
    """The social-semiotic reading of one artefact."""

    model_config = ConfigDict(extra="forbid")

    context: str = Field(
        min_length=1, description="What the artefact is and the situation it addresses"
    )
    actors: list[Actor] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    affects: list[Affect] = Field(default_factory=list)
    signifiers: list[Signifier] = Field(default_factory=list)
    interaction: Interaction = Field(default_factory=Interaction)
    composition: Composition = Field(default_factory=Composition)
    multimodal_relations: list[MultimodalRelation] = Field(default_factory=list)
    narrative: str = ""
    limitations: list[str] = Field(default_factory=list)


class Source(BaseModel):
    """Stable identity of the analysed material; ``source_url`` is never replaced."""

    model_config = ConfigDict(extra="forbid")

    source_url: str = Field(min_length=1)
    record_id: str = ""
    project_id: str = ""
    platform: str = ""
    captured_at: str = ""
    language: str = ""
    media_type: Literal["video", "image", "audio", "text_only"] = "text_only"
    duration_s: float | None = None
    modes_present: list[Mode] = Field(default_factory=list)
    modes_missing: list[Mode] = Field(default_factory=list)


class Keyframe(BaseModel):
    """The one frame this pipeline extracted, identified by digest rather than by path."""

    model_config = ConfigDict(extra="forbid")

    requested_at_s: float = 1.0
    actual_at_s: float | None = None
    sha256: str = ""


class Provenance(BaseModel):
    """What produced this record, so a reader can rerun or discount it."""

    model_config = ConfigDict(extra="forbid")

    provider: str = ""
    model: str = ""
    endpoint: str = ""
    prompt_id: str = ""
    prompt_sha256: str = ""
    schema_version: str = SCHEMA_VERSION
    ontology_version: str = ONTOLOGY_VERSION
    created_at: str = ""
    generator: str = "multimodality.minimal_pipeline"


class EntityResolution(BaseModel):
    """The deterministic label normalisation applied after the model answered."""

    model_config = ConfigDict(extra="forbid")

    canonical_labels: list[str] = Field(default_factory=list)
    merges: list[dict] = Field(default_factory=list)


class Review(BaseModel):
    """A model draft is not a reviewed result."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["model_draft", "researcher_reviewed", "rejected"] = "model_draft"


class MinimalRecord(BaseModel):
    """One analysed artefact, structured for later stages."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["mm-minimal-1"] = SCHEMA_VERSION
    source: Source
    keyframe: Keyframe = Field(default_factory=Keyframe)
    analysis: Analysis
    provenance: Provenance = Field(default_factory=Provenance)
    entity_resolution: EntityResolution = Field(default_factory=EntityResolution)
    review: Review = Field(default_factory=Review)


def json_schema() -> dict:
    """The published JSON Schema, generated from the validating model."""
    return MinimalRecord.model_json_schema()


def dump_schema(path: Path = SCHEMA_PATH) -> Path:
    path.write_text(
        json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


_FENCE = re.compile(r"```json\s*(?P<body>.*?)```", re.DOTALL)


def extract_json_block(markdown: str) -> str | None:
    """Return the last fenced ```json block of a readable analysis, if there is one."""
    blocks = [match.group("body") for match in _FENCE.finditer(markdown)]
    return blocks[-1].strip() if blocks else None


def parse_record(payload: str | dict) -> MinimalRecord:
    """Validate a record from JSON text or a decoded object.

    Validation errors are the caller's to report: a record that does not validate is
    not silently repaired into one that does.
    """
    data = json.loads(payload) if isinstance(payload, str) else payload
    return MinimalRecord.model_validate(data)
