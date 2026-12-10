"""Entity linking as a plugin step (#833), off unless a researcher switches it on.

The strategy's prompt produces actors with a role; it must not produce identities. Identity comes from
the registry, through a deterministic path that can be re-run and checked, so this module keeps the two
apart:

* the **producer** chooses spans (alias ruler over approved names, or spaCy when a pipeline is supplied);
* the **linker** decides identity or abstains;
* the **record** keeps the mention, the decision, the candidates it rejected and the provenance.

Three rules are enforced here rather than documented:

1. A run with no registry configured extracts nothing. `NullProducer` is the default, so an unconfigured
   project cannot accidentally link against a stale registry.
2. A mention without a source revision is refused by the producer: offsets that cannot be re-checked are
   not evidence.
3. Linking is only allowed for the project the registry was scoped to. A cross-project link is the quiet
   way a party-level count acquires someone else's parties.

The political-science strategy imports this; nothing in the TOMI-LOCKED cores does.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from laclaugpt_data_analysis.stage3.political_science.entities import (  # noqa: E402
    EntityRegistry,
    Mention,
    assert_registry_scope,
)
from laclaugpt_data_analysis.stage3.political_science.linking import (  # noqa: E402
    LinkResult,
    link_mentions,
)
from laclaugpt_data_analysis.stage3.political_science.output import (  # noqa: E402
    EntityLinkRecord,
    LinkProvenance,
    config_digest,
    to_records,
)
from laclaugpt_data_analysis.stage3.political_science.producers import (  # noqa: E402
    AliasRulerProducer,
    MentionProducer,
    NullProducer,
)


@dataclass(frozen=True)
class ResolutionSettings:
    """The subset of the strategy settings this step reads. Unknown keys are ignored here, not silently
    accepted by the runner: the runner validates its own settings file."""

    enabled: bool = False
    entity_types: tuple[str, ...] = ()
    jurisdictions: tuple[str, ...] = ()
    min_score: float = 0.9
    min_margin: float = 0.05
    require_reviewed_links_for_graph: bool = True

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any] | None) -> "ResolutionSettings":
        block = dict(payload or {})
        return cls(
            enabled=bool(block.get("enabled", False)),
            entity_types=tuple(block.get("entity_types") or ()),
            jurisdictions=tuple(block.get("jurisdictions") or ()),
            min_score=float(block.get("min_score", 0.9)),
            min_margin=float(block.get("min_margin", 0.05)),
            require_reviewed_links_for_graph=bool(
                block.get("require_reviewed_links_for_graph", True)
            ),
        )


def _producer_for(registry: EntityRegistry) -> MentionProducer:
    """Alias ruler over every approved name in the registry.

    spaCy is deliberately not the default: it is not a dependency of this repository, and a producer
    that silently degrades to nothing would make a run look clean while extracting no mentions. When a
    pipeline is supplied by a caller, `producer=` overrides this.
    """
    aliases: list[str] = []
    for entity in registry.active():
        aliases.extend(entity.all_names)
    if not aliases:
        return NullProducer()
    return AliasRulerProducer(aliases=tuple(aliases))


def resolve_entities(
    text: str,
    *,
    project_id: str,
    registry: EntityRegistry | None,
    settings: ResolutionSettings,
    source_id: str,
    source_revision: str,
    language: str,
    evidence_id: str = "",
    producer: MentionProducer | None = None,
    run_id: str = "",
) -> list[EntityLinkRecord]:
    """Extract mentions from ``text`` and link them. Returns an empty list when disabled or unconfigured."""
    if not settings.enabled:
        return []
    if registry is None:
        return []

    assert_registry_scope(registry, project_id)

    extractor = producer or _producer_for(registry)
    mentions: Sequence[Mention] = extractor.extract(
        text,
        language=language,
        source_id=source_id,
        source_revision=source_revision,
        evidence_id=evidence_id,
    )
    if not mentions:
        return []

    results: list[LinkResult] = []
    entity_type = settings.entity_types[0] if len(settings.entity_types) == 1 else None
    jurisdiction = settings.jurisdictions[0] if len(settings.jurisdictions) == 1 else None
    results.extend(
        link_mentions(
            mentions,
            registry,
            entity_type=entity_type,
            jurisdiction=jurisdiction,
            min_score=settings.min_score,
            min_margin=settings.min_margin,
        )
    )

    provenance = LinkProvenance(
        producer=extractor.name,
        registry_version=getattr(registry, "schema_version", ""),
        config_digest=config_digest(
            {
                "min_score": settings.min_score,
                "min_margin": settings.min_margin,
                "entity_types": list(settings.entity_types),
                "jurisdictions": list(settings.jurisdictions),
            }
        ),
        run_id=run_id,
    )
    return to_records(list(mentions), results, project_id=project_id, provenance=provenance)


def graph_eligible(
    records: Sequence[EntityLinkRecord], settings: ResolutionSettings
) -> list[EntityLinkRecord]:
    """Which links may enter the graph.

    When ``require_reviewed_links_for_graph`` is on (the default), a proposed link is not enough: an
    unreviewed identity would be published as fact. Approved links only.
    """
    if not settings.require_reviewed_links_for_graph:
        return [r for r in records if r.entity_id]
    return [r for r in records if r.entity_id and r.review_status == "approved"]
