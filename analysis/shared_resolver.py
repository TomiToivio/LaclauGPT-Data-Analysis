"""Bind the existing shared entity resolver into the private core review (#929, #866, #833).

There are two things in this repository that both call themselves a resolver, and they had no
adapter between them:

* ``laclaugpt_data_analysis.merge_registry.MergeRegistry`` — the **shared** resolver: validated,
  checksum-pinned registry entries, category- and scope-aware, with explicit ``unresolved`` and
  ``review`` abstentions. It exposes ``resolve(category, alias, *, country, language, source,
  polarity)`` and ``Resolution.as_metadata()``.
* ``analysis.core_review.review(resolver=...)`` — which expects ``resolver.resolve(mention,
  scope=...)`` returning something with ``.as_dict()``.

So anyone wiring the review had to hand-roll the glue, and hand-rolled glue is how a second,
drifting identity path begins. This module is that adapter, and only that adapter: it adds no
matching rule, no alias table and no fallback. Every abstention the registry produces is passed
through as an abstention.

Two deliberate refusals:

* **Scope is not a country.** ``core_review`` passes ``scope=item.project_id`` (for example
  ``ai26``). Treating a project id as a country would silently narrow or widen resolution, so a
  scope becomes ``country`` only when it is a two-letter code; otherwise it is recorded and unused.
* **No default category guessing.** A mention is resolved as one explicit category (default
  ``entity``), because ``person`` and ``entity`` are different questions and picking one silently
  would turn a name collision into a merge.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Binding:
    """One resolution as the review records it: a claim plus the registry revision behind it."""

    raw_label: str
    canonical_label: str
    canonical_id: str
    status: str
    registry_sha256: str
    category: str
    scope: str = ""

    @property
    def settled(self) -> bool:
        """Whether the caller may use the canonical label. Anything else is a question, not an answer.

        The vocabulary is the registry's own (``SETTLED_STATUSES``), imported rather than restated:
        a second copy of a status list is exactly how "proposed" becomes "approved" in one path and
        not the other. A ``keep_separate`` decision is settled — it is a decision that these are
        *not* the same identity — but it never rewrites the label.
        """
        from laclaugpt_data_analysis.merge_registry import SETTLED_STATUSES

        return self.status in SETTLED_STATUSES

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "surface": self.raw_label,
            "canonical_label": self.canonical_label,
            "canonical_id": self.canonical_id,
            "status": self.status,
            "registry_sha256": self.registry_sha256,
            "category": self.category,
            "settled": self.settled,
        }
        if self.scope:
            payload["scope"] = self.scope
        return payload


def _as_country(scope: str | None) -> str:
    """A scope becomes a country only when it *is* one. A project id is not a place."""
    value = (scope or "").strip().upper()
    return value if len(value) == 2 and value.isalpha() else ""


class RegistryResolver:
    """The shared ``MergeRegistry`` behind the interface the core review calls.

    ``registry`` is any object with a ``resolve(category, alias, **context)`` method returning an
    object with ``raw_label``, ``canonical_label``, ``canonical_id``, ``status`` and
    ``registry_sha256`` — normally ``MergeRegistry``. It is passed in rather than loaded here so the
    caller owns which pinned revision is in force.
    """

    def __init__(self, registry: Any, *, category: str = "entity", language: str = "") -> None:
        if category not in {"entity", "person", "theme", "topic"}:
            raise ValueError(f"unsupported resolution category: {category}")
        self.registry = registry
        self.category = category
        self.language = language

    @property
    def revision(self) -> str:
        """The registry revision this resolver answers from; recorded with every document."""
        return str(getattr(self.registry, "sha256", "") or "")

    def resolve(self, mention: str, *, scope: str | None = None) -> Binding:
        resolution = self.registry.resolve(
            self.category,
            mention,
            country=_as_country(scope),
            language=self.language,
        )
        return Binding(
            raw_label=resolution.raw_label,
            canonical_label=resolution.canonical_label,
            canonical_id=resolution.canonical_id,
            status=resolution.status,
            registry_sha256=resolution.registry_sha256,
            category=getattr(resolution, "category", self.category),
            scope=scope or "",
        )


def bind(registry: Any, *, category: str = "entity", language: str = "") -> RegistryResolver:
    """Convenience constructor, and the one import a caller needs."""
    return RegistryResolver(registry, category=category, language=language)
