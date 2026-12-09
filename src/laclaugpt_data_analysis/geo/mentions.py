"""From Stage 0 place mentions to an evidenced location role, and then — only then — to a feature.

The separation the issue asks for is the one this module implements in three steps.

1. **A mention is a span.** GPE/LOC/FAC entities from the existing spaCy layer are occurrence records. They are
   not places, and they are certainly not one place.
2. **A role is an act of reading.** "Headquarters", "published in", "the territory discussed" and "an event
   location" are different claims about the same string. Each needs a cue in the text, the cue is quoted, and an
   uncued name stays a plain ``mention`` with zero confidence rather than being promoted by guesswork.
3. **A canonical id is a resolution.** The surface form is resolved through the existing entity-resolution
   layer; an ambiguous or unresolved name is returned as unresolved with its alternatives, and it is never
   geocoded into a plausible-looking coordinate.

No model is called here, and the cue table is data: the researcher edits the codebook, not this file.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import asdict, is_dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from .models import LocationRole

SpacyLocationLabel = Literal["GPE", "LOC", "FAC"]

#: Only these spaCy labels are place-like. PERSON, ORG and NORP are not, and treating them as places is how a
#: minister's name becomes a map pin.
LOCATION_LABELS: frozenset[str] = frozenset({"GPE", "LOC", "FAC"})


class LocationMention(BaseModel):
    """One place-like span in one document, keeping its offsets and the revision it was read from."""

    mention_id: str
    surface: str
    start: int
    end: int
    label: SpacyLocationLabel
    language: str = ""
    source_id: str = ""
    source_revision: str = ""
    evidence_id: str = ""

    @property
    def normalized(self) -> str:
        text = unicodedata.normalize("NFKC", self.surface).strip().casefold()
        return " ".join(text.split())


class RoleAssignment(BaseModel):
    """The role a cue supports, the cue itself, and how much the reading is worth."""

    mention_id: str
    role: LocationRole
    cue: str = ""
    confidence: float = 0.0
    review_status: Literal["proposed", "approved", "abstained"] = "proposed"
    reason: str = ""

    @property
    def is_evidenced(self) -> bool:
        return bool(self.cue)


class PlaceReference(BaseModel):
    """A place the corpus refers to, ready for geocoding: canonical id, role, evidence, no coordinate yet."""

    feature_id: str
    label: str
    role: LocationRole
    mention_ids: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    source_url: str | None = None
    language: str = ""
    alternatives: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    notes: list[str] = Field(default_factory=list)


class EntityResolver(Protocol):
    """The existing entity-resolution layer (#273, #841), duck-typed: canonical ids or nothing."""

    def candidates(self, surface: str, *, language: str = "") -> list[str]: ...


class Stage0Resolver:
    """Adapter over Stage 0 mention records (#841): the canonical id and the alternatives behind it.

    Stage 0 already matches spans against a researcher-approved registry and records the method, the score and
    the alternatives each match beat. This class reads those records rather than re-matching, so the spatial
    layer inherits the same normalisation and never mints an id.
    """

    def __init__(self, records: Iterable[Mapping[str, Any] | Any]) -> None:
        self._records: list[dict[str, Any]] = []
        for record in records:
            dump = getattr(record, "model_dump", None)
            if callable(dump):  # pydantic MentionRecord
                payload: Mapping[str, Any] = dump()
            elif is_dataclass(record) and not isinstance(record, type):  # stage0.entities.Mention
                payload = asdict(record)  # type: ignore[arg-type]
            else:
                payload = record
            self._records.append(dict(payload))

    def candidates(self, surface: str, *, language: str = "") -> list[str]:
        wanted = _fold(surface)
        for record in self._records:
            if _fold(str(record.get("surface", ""))) != wanted:
                continue
            alternatives = sorted(
                {
                    str(item[0])
                    for item in record.get("alternatives") or []
                    if isinstance(item, list | tuple) and item and item[0]
                }
            )
            if record.get("resolved", True) and record.get("canonical_id"):
                return [str(record["canonical_id"])]
            return alternatives
        return []


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).strip().casefold().split())


def location_mentions_from_registry(
    text: str,
    registry: Any,
    *,
    language: str = "",
    allow_fuzzy: bool = False,
    location_types: tuple[str, ...] = ("place", "location", "country", "region", "city"),
) -> list[LocationMention]:
    """Place spans from the Stage 0 registry matcher, filtered by the entity's declared type.

    A registry that does not declare a type cannot be used to decide that something is a place, so an untyped
    entity is skipped rather than assumed.

    *Offsets:* Stage 0 matches on its normalised copy (whitespace collapsed, casefolded), so the offsets here
    index that copy, not the raw text. Pass the same normalised string to ``assign_role`` — mixing the two
    silently shifts every cue window by the collapsed whitespace.
    """
    from laclaugpt_data_analysis.stage0.entities import match_entities

    by_id = {entity.canonical_id: entity for entity in registry.entities}
    mentions: list[LocationMention] = []
    for match in match_entities(text, registry, language=language, allow_fuzzy=allow_fuzzy):
        entity = by_id.get(match.canonical_id)
        if entity is None or entity.entity_type not in location_types:
            continue
        mentions.append(
            LocationMention(
                mention_id=f"m{len(mentions)}",
                surface=match.surface,
                start=match.start,
                end=match.end,
                label="LOC",
                language=language,
            )
        )
    return mentions


def location_mentions(spacy_result: dict) -> list[LocationMention]:
    """Filter a Stage 0 spaCy result down to place-like mentions, keeping offsets and revision."""
    mentions: list[LocationMention] = []
    for index, item in enumerate(spacy_result.get("mentions", [])):
        label = str(item.get("spacy_label", ""))
        if label not in LOCATION_LABELS:
            continue
        mentions.append(
            LocationMention(
                mention_id=str(item.get("mention_id") or f"m{index}"),
                surface=str(item.get("surface_form", "")),
                start=int(item.get("start_offset", 0)),
                end=int(item.get("end_offset", 0)),
                label=label,  # type: ignore[arg-type]
                language=str(item.get("language", spacy_result.get("language", ""))),
                source_id=str(item.get("source_id", "")),
                source_revision=str(item.get("source_revision", "")),
                evidence_id=str(item.get("evidence_id", "")),
            )
        )
    return mentions


def _cue_pattern(cue: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(cue)}(?!\w)", re.IGNORECASE)


def assign_role(
    text: str,
    mention: LocationMention,
    cues: dict[str, list[str]],
    *,
    window: int = 90,
) -> RoleAssignment:
    """Match the researcher's cue table against the sentence around the mention, in both directions.

    Both directions matter: "in Helsinki" puts the cue before the name and "Helsinki, where the ministry sits"
    puts it after. A cue found is quoted; no cue found means the name keeps its bare ``mention`` role and
    confidence 0.0.
    """
    context = text[max(0, mention.start - window) : mention.end + window]
    for role, phrases in cues.items():
        for phrase in phrases:
            if not phrase.strip():
                continue
            match = _cue_pattern(phrase).search(context)
            if match:
                return RoleAssignment(
                    mention_id=mention.mention_id,
                    role=role,  # type: ignore[arg-type]
                    cue=match.group(0),
                    confidence=0.5,
                    review_status="proposed",
                    reason=(
                        "cue match only; role assignment needs human review before it is treated as evidenced"
                    ),
                )
    return RoleAssignment(
        mention_id=mention.mention_id,
        role="mention",
        confidence=0.0,
        review_status="abstained",
        reason="no cue in the cue table matched; a bare name is a mention, not a role",
    )


def resolve_mentions(
    mentions: list[LocationMention],
    roles: dict[str, RoleAssignment],
    resolver: EntityResolver | None,
    *,
    source_url: str | None = None,
) -> tuple[list[PlaceReference], list[PlaceReference]]:
    """Split mentions into resolved places and unresolved ones, keeping the reason for each miss.

    A resolver that returns two canonical ids has not resolved anything: the mention is returned unresolved with
    the alternatives attached, because the choice between them is a research decision.
    """
    resolved: list[PlaceReference] = []
    unresolved: list[PlaceReference] = []
    for mention in mentions:
        role = roles.get(mention.mention_id) or assign_role("", mention, {})
        by_id: dict[str, PlaceReference] = {}
        if resolver is not None:
            for feature_id in resolver.candidates(mention.surface, language=mention.language):
                by_id.setdefault(
                    feature_id,
                    PlaceReference(
                        feature_id=feature_id,
                        label=mention.surface,
                        role=role.role,
                        source_url=source_url or mention.source_id or None,
                        language=mention.language,
                        confidence=role.confidence,
                    ),
                )
        if len(by_id) == 1:
            reference = next(iter(by_id.values()))
            reference.mention_ids.append(mention.mention_id)
            reference.evidence.extend(
                [item for item in (mention.evidence_id, mention.mention_id) if item]
            )
            existing = next(
                (item for item in resolved if item.feature_id == reference.feature_id), None
            )
            if existing is not None:
                existing.mention_ids.extend(reference.mention_ids)
                existing.evidence.extend(reference.evidence)
                existing.evidence = sorted(set(existing.evidence))
            else:
                resolved.append(reference)
            continue
        unresolved.append(
            PlaceReference(
                feature_id="",
                label=mention.surface,
                role=role.role,
                mention_ids=[mention.mention_id],
                evidence=[item for item in (mention.evidence_id, mention.mention_id) if item],
                source_url=source_url or mention.source_id or None,
                language=mention.language,
                alternatives=sorted(by_id),
                confidence=role.confidence,
                notes=[
                    "ambiguous: several canonical ids match"
                    if by_id
                    else "unresolved: no canonical id matched"
                ],
            )
        )
    return resolved, unresolved


__all__ = [
    "LOCATION_LABELS",
    "EntityResolver",
    "LocationMention",
    "PlaceReference",
    "RoleAssignment",
    "SpacyLocationLabel",
    "Stage0Resolver",
    "assign_role",
    "location_mentions",
    "location_mentions_from_registry",
    "resolve_mentions",
]
