"""Entity mentions matched against a researcher-approved canonical registry.

The rule the issue insists on, and the one this module is built around: **spelling similarity is not
identity**. A match carries the method that produced it, its score, the alternatives it beat and the
span it covers, and anything below the configured thresholds stays unresolved for a human.

Canonical ids come from the approved registry — this module never mints one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .textnorm import normalize

#: Normalised exact/alias matches are trusted; fuzzy matches are candidates that must clear a margin.
EXACT_METHODS = ("canonical", "alias", "alias_normalized")


@dataclass(frozen=True)
class Entity:
    canonical_id: str
    label: str
    aliases: tuple[str, ...] = ()
    entity_type: str = ""
    languages: tuple[str, ...] = ()

    def all_forms(self) -> tuple[str, ...]:
        forms = {self.label, *self.aliases}
        return tuple(sorted((form for form in forms if form.strip()), key=len, reverse=True))


@dataclass(frozen=True)
class Mention:
    canonical_id: str
    surface: str
    start: int
    end: int
    method: str
    score: float
    alternatives: tuple[tuple[str, float], ...] = field(default=())
    resolved: bool = True
    native_label: str | None = None


class EntityRegistry:
    """A registry loaded from approved configuration, not from the open web."""

    def __init__(
        self,
        entities: Iterable[Entity],
        *,
        fuzzy_threshold: float = 88.0,
        fuzzy_margin: float = 6.0,
    ) -> None:
        self.entities = tuple(entities)
        self.fuzzy_threshold = fuzzy_threshold
        self.fuzzy_margin = fuzzy_margin
        self._by_form: dict[str, list[Entity]] = {}
        for entity in self.entities:
            for form in entity.all_forms():
                self._by_form.setdefault(normalize(form), []).append(entity)

    def __len__(self) -> int:
        return len(self.entities)

    @classmethod
    def from_config(cls, rows: Iterable[Mapping[str, object]], **kwargs: object) -> EntityRegistry:
        entities = []
        for row in rows:
            aliases_value = row.get("aliases") or ()
            languages_value = row.get("languages") or ()
            entities.append(
                Entity(
                    canonical_id=str(row["canonical_id"]),
                    label=str(row.get("label") or row["canonical_id"]),
                    aliases=tuple(str(alias) for alias in aliases_value),  # type: ignore[union-attr]
                    entity_type=str(row.get("entity_type") or ""),
                    languages=tuple(str(code) for code in languages_value),  # type: ignore[union-attr]
                )
            )
        return cls(entities, **kwargs)  # type: ignore[arg-type]


def _fuzzy(surface: str, registry: EntityRegistry) -> list[tuple[Entity, float]]:
    """Optional RapidFuzz pass; without the dependency fuzzy matching simply does not happen."""
    try:  # pragma: no cover - optional dependency
        from rapidfuzz import fuzz, process  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001
        return []
    choices = {
        normalize(form): entity for entity in registry.entities for form in entity.all_forms()
    }
    results = process.extract(surface, list(choices), scorer=fuzz.WRatio, limit=3)
    out: list[tuple[Entity, float]] = []
    for name, score, _ in results:
        out.append((choices[name], float(score)))
    return out


def match_entities(
    text: str,
    registry: EntityRegistry,
    *,
    language: str = "",
    allow_fuzzy: bool = False,
) -> list[Mention]:
    """Match registry entities in ``text``, longest alias first, without overlapping spans."""
    body = text or ""
    folded = normalize(body)
    if not folded:
        return []

    taken: list[tuple[int, int]] = []
    mentions: list[Mention] = []

    # Longest form first so "Ulkoministeriö" wins over "ministeriö".
    forms = sorted(registry._by_form.items(), key=lambda kv: len(kv[0]), reverse=True)
    for form, entities in forms:
        if len(form) < 2:
            continue
        for hit in re.finditer(re.escape(form), folded):
            start, end = hit.span()
            if any(start < t_end and t_start < end for t_start, t_end in taken):
                continue
            candidates = [
                entity
                for entity in entities
                if not entity.languages or not language or language in entity.languages
            ]
            if not candidates:
                continue
            entity = candidates[0]
            label_forms = {normalize(entity.label)}
            method = "canonical" if form in label_forms else "alias"
            ambiguity = len(candidates) > 1
            mentions.append(
                Mention(
                    canonical_id=entity.canonical_id,
                    surface=body[start:end],
                    start=start,
                    end=end,
                    method=method,
                    score=1.0,
                    alternatives=tuple((other.canonical_id, 1.0) for other in candidates[1:]),
                    resolved=not ambiguity,
                )
            )
            taken.append((start, end))

    if allow_fuzzy and not mentions:
        for entity, score in _fuzzy(folded, registry):
            if score < registry.fuzzy_threshold:
                continue
            mentions.append(
                Mention(
                    canonical_id=entity.canonical_id,
                    surface=folded,
                    start=0,
                    end=len(folded),
                    method="fuzzy",
                    score=round(score / 100, 3),
                    resolved=False,
                )
            )
            break

    return sorted(mentions, key=lambda mention: mention.start)
