"""Mentions, entities and a reversible registry (#833).

The separation this module enforces is the one the issue asks for first: **a mention is not an entity**.

A mention is an occurrence — a span in one document, in one language, produced by one extraction method, at one
offset. An entity is an identity — a person, party, parliamentary group, institution or committee that persists
across documents and languages, carries external identifiers, has dated validity, and may be revised.

Keeping them apart is what makes the rest honest. A NER model finds spans; it does not decide that
"Marin", "Sanna Marin" and "Sanna Marinin" are one person, still less that a party and its parliamentary group
are the same thing. Those are linking decisions, they are reversible, and they are recorded.

**Nothing here merges automatically.** ``EntityRegistry.merge`` is an explicit act with a reason and a
reversible history; ``linking`` proposes, and anything ambiguous abstains.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EntityType = Literal[
    "person",
    "party",
    "ep_group",
    "parliamentary_group",
    "institution",
    "committee",
    "constituency",
    "office",
    "concept",
]

#: Types that must never be conflated, however similar their names. A party, its parliamentary group and its
#: European group are three different things with three different memberships and dates.
_DISTINCT_KINDS: tuple[EntityType, ...] = ("party", "ep_group", "parliamentary_group")

ReviewStatus = Literal["proposed", "approved", "rejected", "abstained"]
ExtractionMethod = Literal["spacy", "entity_ruler", "alias_lookup", "asr", "ocr", "manual"]
MentionRole = Literal["speaker", "depicted", "publisher", "target", "unassigned"]


class ExternalId(BaseModel):
    """One identifier in someone else's system, with the snapshot it came from."""

    scheme: Literal["parliamentsampo", "partyfacts", "polpal", "wikidata", "finto", "official"]
    value: str
    #: The reference snapshot this came from. An identifier without its snapshot cannot be re-verified later.
    snapshot: str = ""
    retrieved_at: datetime | None = None
    source_url: str | None = None

    @field_validator("value")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("an external identifier needs a value")
        return value


class Mention(BaseModel):
    """One occurrence of a name in one document. Immutable in practice: the mention table is the record.

    ``surface`` keeps the original characters, diacritics included. ``start``/``end`` are offsets into the
    source revision named by ``source_revision``; without that revision the offsets cannot be checked.
    """

    mention_id: str
    surface: str
    start: int
    end: int
    language: str
    source_id: str
    source_revision: str = ""
    evidence_id: str = ""
    extraction_method: ExtractionMethod = "manual"
    role: MentionRole = "unassigned"
    #: The speaker of the containing document, when the document has one. A speaker is not automatically the
    #: entity the document is *about*.
    speaker_id: str | None = None

    @model_validator(mode="after")
    def _span_is_ordered(self) -> Mention:
        if self.end < self.start:
            raise ValueError(
                f"mention {self.mention_id}: end {self.end} precedes start {self.start}"
            )
        if self.end - self.start != len(self.surface):
            raise ValueError(
                f"mention {self.mention_id}: span width {self.end - self.start} does not match surface length "
                f"{len(self.surface)} — offsets and text disagree"
            )
        if not self.surface.strip():
            raise ValueError(f"mention {self.mention_id}: empty surface")
        return self


class MergeRecord(BaseModel):
    """One reversible administrative act on the registry."""

    action: Literal["merge", "split", "rename", "attach_external_id"]
    source_id: str
    target_id: str = ""
    reason: str
    actor: str = "LaclauGPT"
    at: datetime = Field(default_factory=lambda: datetime.now().astimezone())
    #: What to restore on split, so the act is genuinely reversible and not merely annotated.
    restored_aliases: tuple[str, ...] = ()


class EntityRecord(BaseModel):
    """One identity in the registry."""

    entity_id: str
    entity_type: EntityType
    jurisdiction: str
    preferred_name: str
    aliases: tuple[str, ...] = ()
    #: Aliases that differ by language. Kept separate from ``aliases`` so a Finnish form is not treated as a
    #: spelling variant of a Swedish one.
    aliases_by_language: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    external_ids: tuple[ExternalId, ...] = ()
    valid_from: date | None = None
    valid_to: date | None = None
    provenance: str = ""
    review_status: ReviewStatus = "proposed"
    #: Set only by an approved merge. A record pointing at another is not deleted: deletion would make the
    #: merge irreversible.
    merged_into: str | None = None
    history: tuple[MergeRecord, ...] = ()

    @model_validator(mode="after")
    def _party_kinds_stay_apart(self) -> EntityRecord:
        if self.entity_type in _DISTINCT_KINDS and self.merged_into:
            raise ValueError(
                f"{self.entity_id}: a {self.entity_type} may not be merged into another entity — party, "
                "European group and parliamentary group are distinct kinds with distinct memberships"
            )
        return self

    @property
    def all_names(self) -> tuple[str, ...]:
        names = [self.preferred_name, *self.aliases]
        for forms in self.aliases_by_language.values():
            names.extend(forms)
        return tuple(dict.fromkeys(name for name in names if name.strip()))


class RegistryScopeError(RuntimeError):
    """Raised when one project tries to read another project's registry."""


class EntityRegistry(BaseModel):
    """The registry: identities, their aliases, their identifiers and their history."""

    schema_version: str = "political-science-entities-1"
    project_id: str
    entities: dict[str, EntityRecord] = Field(default_factory=dict)

    def add(self, record: EntityRecord) -> EntityRecord:
        if record.entity_id in self.entities:
            raise ValueError(f"entity {record.entity_id} already exists; use merge or add_alias")
        self.entities[record.entity_id] = record
        return record

    def get(self, entity_id: str) -> EntityRecord:
        record = self.entities[entity_id]
        # Resolve a merge chain to the current identity rather than returning a tombstone.
        seen: set[str] = set()
        while record.merged_into:
            if record.merged_into in seen:
                raise ValueError(f"merge cycle at {record.entity_id}")
            seen.add(record.merged_into)
            record = self.entities[record.merged_into]
        return record

    def add_alias(self, entity_id: str, alias: str, *, language: str | None = None) -> EntityRecord:
        record = self.entities[entity_id]
        if language:
            forms = tuple(dict.fromkeys((*record.aliases_by_language.get(language, ()), alias)))
            record.aliases_by_language = {**record.aliases_by_language, language: forms}
        else:
            record.aliases = tuple(dict.fromkeys((*record.aliases, alias)))
        return record

    def merge(
        self, source_id: str, target_id: str, *, reason: str, actor: str = "LaclauGPT"
    ) -> MergeRecord:
        """Merge ``source_id`` into ``target_id``, reversibly.

        The source record is *kept* and pointed at the target, with its aliases and identifiers copied across.
        An irreversible merge loses the evidence that the two were ever separate, which is exactly what a
        later reviewer needs in order to disagree.
        """
        if source_id == target_id:
            raise ValueError("an entity cannot be merged into itself")
        source, target = self.entities[source_id], self.entities[target_id]
        if source.entity_type != target.entity_type:
            raise ValueError(
                f"refusing to merge {source.entity_type} into {target.entity_type}: type is an identity "
                "property, not a label"
            )
        if source.jurisdiction != target.jurisdiction:
            raise ValueError(
                f"refusing to merge across jurisdictions ({source.jurisdiction} → {target.jurisdiction}) "
                "without an explicit crosswalk"
            )
        restored = tuple(dict.fromkeys((*target.aliases, *source.all_names)))
        target.aliases = restored
        target.external_ids = tuple(
            {i.value: i for i in (*target.external_ids, *source.external_ids)}.values()
        )
        record = MergeRecord(
            action="merge",
            source_id=source_id,
            target_id=target_id,
            reason=reason,
            actor=actor,
            restored_aliases=tuple(source.all_names),
        )
        target.history = (*target.history, record)
        source.history = (*source.history, record)
        source.merged_into = target_id
        return record

    def split(self, source_id: str) -> EntityRecord:
        """Undo the most recent merge of ``source_id``, restoring the aliases it had before."""
        source = self.entities[source_id]
        if not source.merged_into:
            raise ValueError(f"{source_id} is not merged")
        target = self.entities[source.merged_into]
        last = next((r for r in reversed(source.history) if r.action == "merge"), None)
        if last is not None:
            target.aliases = tuple(a for a in target.aliases if a not in set(last.restored_aliases))
        source.merged_into = None
        return source

    def active(self) -> tuple[EntityRecord, ...]:
        """Records that are not tombstoned, in stable id order."""
        return tuple(
            record for eid, record in sorted(self.entities.items()) if not record.merged_into
        )


def assert_registry_scope(registry: EntityRegistry, project_id: str) -> None:
    """A registry belongs to one project; reading across projects is refused, not filtered.

    Filtering would be a weaker promise: the caller would still have loaded the other project's identities into
    memory. Refusing keeps the boundary where the data-protection rules put it.
    """
    if registry.project_id.strip().casefold() != project_id.strip().casefold():
        raise RegistryScopeError(
            f"registry belongs to project '{registry.project_id}', not '{project_id}': "
            "cross-project entity lookup is not authorised"
        )
