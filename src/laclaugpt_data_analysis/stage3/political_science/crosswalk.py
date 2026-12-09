"""Crosswalk validation across reference systems (#833).

A crosswalk is a claim that *this identifier in that system is that entity in ours*. It is not a merge, and it
is not a synonym: Party Facts and Wikidata and PolPaL each assert different things, from different evidence, at
different times, and a party that split in 2019 keeps both its parent and its successor identifiers.

Three rules, each of which this module enforces rather than documents:

* **A crosswalk row is checked against the registry it points into** — the entity must exist and the type must
  agree. A person identifier attached to a party entity is a corrupted crosswalk, not a labelling choice.
* **Conflicts are reported, never resolved by precedence.** If one source identifier maps to two entities, or
  one entity claims two different values from the same scheme, that is a finding for a human. Choosing "the
  latest" silently would delete the disagreement.
* **Source assertions are preserved verbatim**, with the snapshot they came from, so a later reviewer can
  re-verify without the network.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from .entities import EntityRegistry

_SCHEMES = ("parliamentsampo", "partyfacts", "polpal", "wikidata", "finto", "official")


@dataclass(frozen=True)
class CrosswalkRow:
    entity_id: str
    scheme: str
    value: str
    snapshot: str
    #: The source's own assertion, kept as written: a name, a date range, a membership statement.
    source_assertion: str = ""
    #: Whether the source claims this identifier for the whole life of the entity or only for a period.
    valid_from: date | None = None
    valid_to: date | None = None
    method: str = "manual"
    review_status: str = "proposed"


@dataclass
class CrosswalkReport:
    rows: int = 0
    accepted: list[CrosswalkRow] = field(default_factory=list)
    unknown_entity: list[CrosswalkRow] = field(default_factory=list)
    type_mismatch: list[tuple[CrosswalkRow, str]] = field(default_factory=list)
    missing_snapshot: list[CrosswalkRow] = field(default_factory=list)
    duplicates: list[tuple[str, str, list[str]]] = field(default_factory=list)
    unknown_scheme: list[CrosswalkRow] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(
            (
                self.unknown_entity,
                self.type_mismatch,
                self.missing_snapshot,
                self.duplicates,
                self.unknown_scheme,
            )
        )

    def summary(self) -> dict[str, int]:
        return {
            "rows": self.rows,
            "accepted": len(self.accepted),
            "unknown_entity": len(self.unknown_entity),
            "type_mismatch": len(self.type_mismatch),
            "missing_snapshot": len(self.missing_snapshot),
            "duplicates": len(self.duplicates),
            "unknown_scheme": len(self.unknown_scheme),
        }


def validate_crosswalk(
    rows: Iterable[CrosswalkRow],
    registry: EntityRegistry,
    *,
    expected_types: dict[str, str] | None = None,
) -> CrosswalkReport:
    """Check rows against the registry. Never mutates either input.

    ``expected_types`` maps a scheme to the entity type its identifiers denote (``partyfacts`` → ``party``),
    because the commonest crosswalk error is a party identifier filed against a parliamentary group.
    """
    report = CrosswalkReport()
    seen_value: dict[tuple[str, str], list[str]] = {}
    seen_entity: dict[tuple[str, str], list[str]] = {}

    for row in rows:
        report.rows += 1
        if row.scheme not in _SCHEMES:
            report.unknown_scheme.append(row)
            continue
        if not row.snapshot.strip():
            report.missing_snapshot.append(row)
            continue
        entity = registry.entities.get(row.entity_id)
        if entity is None:
            report.unknown_entity.append(row)
            continue
        wanted = (expected_types or {}).get(row.scheme)
        if wanted and entity.entity_type != wanted:
            report.type_mismatch.append((row, entity.entity_type))
            continue
        seen_value.setdefault((row.scheme, row.value), []).append(row.entity_id)
        seen_entity.setdefault((row.entity_id, row.scheme), []).append(row.value)
        report.accepted.append(row)

    for (scheme, value), entity_ids in seen_value.items():
        distinct = sorted(set(entity_ids))
        if len(distinct) > 1:
            report.duplicates.append(
                (f"{scheme}:{value}", "one identifier, several entities", distinct)
            )
    for (entity_id, scheme), values in seen_entity.items():
        distinct = sorted(set(values))
        if len(distinct) > 1:
            report.duplicates.append(
                (f"{entity_id} via {scheme}", "one entity, several identifiers", distinct)
            )

    return report


def merge_crosswalks(
    first: Sequence[CrosswalkRow], second: Sequence[CrosswalkRow]
) -> tuple[CrosswalkRow, ...]:
    """Union two crosswalk files, keeping both sides of every disagreement.

    De-duplication is by ``(entity_id, scheme, value, snapshot)``. Two rows that differ only in snapshot are
    both kept: they are two observations of the source at two times, and collapsing them loses the change.
    """
    combined: dict[tuple[str, str, str, str], CrosswalkRow] = {}
    for row in (*first, *second):
        combined[(row.entity_id, row.scheme, row.value, row.snapshot)] = row
    return tuple(combined[key] for key in sorted(combined))
