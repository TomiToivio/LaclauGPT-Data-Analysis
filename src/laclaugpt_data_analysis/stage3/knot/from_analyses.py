"""Conservative knot extraction from explicit Stage 1/2 output fields (#758)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from .schema import Assemblage, KnotAnalysis, KnotComponent, KnotRelation

_OBJECT_FIELDS = (
    ("signifiers", "signifier", "expressive"),
    ("nodal_points", "signifier", "expressive"),
    ("floating_signifiers", "signifier", "expressive"),
    ("empty_signifier_candidates", "signifier", "expressive"),
    ("imaginaries", "signifier", "discursive"),
    ("formations", "other", "discursive"),
    # A demand is a claim the source makes, not a description of the source's style, so it is
    # `discursive` rather than `expressive`. Added with the canonical field in #918.
    ("demands", "other", "discursive"),
    ("collective_subjects", "collective", "discursive"),
)

_RELATION_KINDS = {
    "articulates": "articulates",
    "articulation": "articulates",
    "equivalence": "articulates",
    "opposes": "opposes",
    "opposition": "opposes",
    "antagonism": "opposes",
    "materializes": "materializes",
    "expresses": "expresses",
    "invites": "invites",
    "invests": "invests",
    "enables": "enables",
    "constrains": "constrains",
    "territorializes": "territorializes",
    "deterritorializes": "deterritorializes",
    "assembles": "assembles",
}


def _records(value: Any) -> Sequence[Mapping[str, Any]]:
    records = getattr(value, "records", value)
    if not isinstance(records, Sequence) or isinstance(records, str | bytes):
        raise TypeError("build_knot expects a snapshot or a sequence of records")
    return records


def _source_url(record: Mapping[str, Any]) -> str:
    value = str(record.get("source_url") or "").strip()
    if not value:
        raise ValueError("every Stage 3 record needs source_url")
    return value


def _component_id(record: Mapping[str, Any], raw_id: str) -> str:
    digest = hashlib.sha256(_source_url(record).encode("utf-8")).hexdigest()[:12]
    return f"component:{digest}:{raw_id}"


def _evidence(value: Mapping[str, Any]) -> list[str]:
    return [str(item) for item in value.get("evidence_ids") or [] if str(item)]


def _entity_kind(value: Mapping[str, Any]) -> str:
    kind = str(value.get("entity_type") or "").casefold()
    if kind in {"person", "human", "individual"}:
        return "human"
    if kind in {"organization", "organisation", "collective", "movement", "party"}:
        return "collective"
    if kind in {"institution", "state", "government", "company", "media"}:
        return "institution"
    return "other"


def _object_label(value: Mapping[str, Any]) -> str:
    return str(value.get("label") or value.get("object_id") or "").strip()


def _explicit_assemblages(analysis: Mapping[str, Any]) -> list[Any]:
    """Read explicit membership from the canonical plugin namespace first.

    ``analysis.plugin_results`` is the collision-safe canonical place for a
    plugin's own objects.  A direct ``analysis.assemblages`` list is accepted for
    synthetic/local input, but it is not written back into a CanonicalRecord.
    """
    direct = analysis.get("assemblages")
    if isinstance(direct, list) and direct:
        return direct
    plugins = analysis.get("plugin_results")
    if isinstance(plugins, Mapping):
        stage3 = plugins.get("stage3")
        if isinstance(stage3, Mapping) and isinstance(stage3.get("assemblages"), list):
            return list(stage3["assemblages"])
    return []


def _add_component(
    *,
    components: list[KnotComponent],
    by_ref: dict[str, str],
    record: Mapping[str, Any],
    raw_id: str,
    label: str,
    kind: str,
    roles: list[str],
    evidence: list[str],
    provenance: dict[str, Any] | None = None,
) -> str:
    component_id = _component_id(record, raw_id)
    if component_id not in {item.component_id for item in components}:
        components.append(
            KnotComponent(
                component_id=component_id,
                label=label,
                kind=kind,  # type: ignore[arg-type]
                roles=roles,  # type: ignore[arg-type]
                evidence_ids=evidence,
                source_ids=[_source_url(record)],
                provenance={
                    "raw_id": raw_id,
                    "raw_label": label,
                    "mapping": "explicit-stage-output",
                    **(provenance or {}),
                },
            )
        )
    by_ref[raw_id] = component_id
    return component_id


def _add_object_components(
    record: Mapping[str, Any],
    analysis: Mapping[str, Any],
    components: list[KnotComponent],
    by_ref: dict[str, str],
    limitations: list[str],
) -> None:
    """Add entity and object components that carry an id, a label and evidence."""
    for entity in analysis.get("entities") or []:
        if not isinstance(entity, Mapping):
            continue
        raw_id = str(entity.get("entity_id") or entity.get("id") or "").strip()
        label = str(entity.get("label") or "").strip()
        evidence = _evidence(entity)
        if not raw_id or not label or not evidence:
            limitations.append(
                f"{_source_url(record)}: entity without id, label or evidence skipped."
            )
            continue
        _add_component(
            components=components,
            by_ref=by_ref,
            record=record,
            raw_id=raw_id,
            label=label,
            kind=_entity_kind(entity),
            roles=["discursive"],
            evidence=evidence,
            provenance={"entity_type": entity.get("entity_type")},
        )

    for field, kind, role in _OBJECT_FIELDS:
        for item in analysis.get(field) or []:
            if not isinstance(item, Mapping):
                continue
            raw_id = str(item.get("object_id") or item.get("id") or "").strip()
            label = _object_label(item)
            evidence = _evidence(item)
            if not raw_id or not label or not evidence:
                limitations.append(
                    f"{_source_url(record)}: {field} item without id, label or evidence skipped."
                )
                continue
            _add_component(
                components=components,
                by_ref=by_ref,
                record=record,
                raw_id=raw_id,
                label=label,
                kind=kind,
                roles=[role],
                evidence=evidence,
                provenance={"analysis_field": field},
            )


def _add_media_components(
    record: Mapping[str, Any],
    analysis: Mapping[str, Any],
    components: list[KnotComponent],
    by_ref: dict[str, str],
    limitations: list[str],
) -> None:
    """Add media-reference components that carry an id and evidence."""
    content = record.get("content")
    if isinstance(content, Mapping):
        for media in content.get("media_references") or []:
            if not isinstance(media, Mapping):
                continue
            metadata = media.get("metadata") or {}
            evidence = _evidence(metadata if isinstance(metadata, Mapping) else {})
            raw_id = str(media.get("ref") or media.get("local_ref") or "").strip()
            if not raw_id or not evidence:
                continue
            kind = (
                "device"
                if str(media.get("kind") or "").casefold() in {"audio", "video"}
                else "document"
            )
            _add_component(
                components=components,
                by_ref=by_ref,
                record=record,
                raw_id=raw_id,
                label=str(media.get("kind") or "media") + ":" + raw_id,
                kind=kind,
                roles=["material"],
                evidence=evidence,
                provenance={"media_kind": media.get("kind")},
            )


def _add_knot_relations(
    record: Mapping[str, Any],
    analysis: Mapping[str, Any],
    relations: list[KnotRelation],
    by_ref: dict[str, str],
    limitations: list[str],
) -> None:
    """Add evidence-backed relations whose endpoints are evidenced components."""
    for relation in (
        list(analysis.get("relations") or [])
        + list(analysis.get("antagonisms") or [])
        + list(analysis.get("actor_entity_relations") or [])
    ):
        if not isinstance(relation, Mapping):
            continue
        source_ref = str(relation.get("source_ref") or "").strip()
        target_ref = str(relation.get("target_ref") or "").strip()
        evidence = _evidence(relation)
        relation_type = str(relation.get("relation_type") or "").casefold()
        kind = _RELATION_KINDS.get(relation_type)
        if not source_ref or not target_ref or not evidence or not kind:
            limitations.append(
                f"{_source_url(record)}: relation {relation_type or '<missing>'} skipped "
                "(unknown type, missing endpoint or missing evidence)."
            )
            continue
        if source_ref not in by_ref or target_ref not in by_ref:
            limitations.append(
                f"{_source_url(record)}: relation {relation.get('relation_id')} skipped "
                "because an endpoint is not an evidenced component."
            )
            continue
        relation_id = f"relation:{hashlib.sha256((_source_url(record) + str(relation.get('relation_id'))).encode()).hexdigest()[:16]}"
        relations.append(
            KnotRelation(
                relation_id=relation_id,
                source=by_ref[source_ref],
                target=by_ref[target_ref],
                kind=kind,  # type: ignore[arg-type]
                interpretation=str(
                    relation.get("interpretation") or f"Observed Stage 2 relation: {relation_type}."
                ),
                evidence_ids=evidence,
                source_ids=[_source_url(record)],
                provenance={
                    "raw_relation_id": relation.get("relation_id"),
                    "raw_type": relation_type,
                },
                assertion_kind="coded",
            )
        )


def _add_knot_assemblages(
    record: Mapping[str, Any],
    analysis: Mapping[str, Any],
    assemblages: list[Assemblage],
    by_ref: dict[str, str],
    limitations: list[str],
) -> None:
    """Add explicit analysis.assemblages whose members resolve to components."""
    for raw in _explicit_assemblages(analysis):
        if not isinstance(raw, Mapping):
            continue
        assemblage_id = str(raw.get("assemblage_id") or raw.get("id") or "").strip()
        label = str(raw.get("label") or "").strip()
        refs = [str(item) for item in raw.get("component_ids") or raw.get("component_refs") or []]
        evidence = _evidence(raw)
        if not assemblage_id or not label or not refs or not evidence:
            limitations.append(
                f"{_source_url(record)}: assemblage without id, label, members or evidence skipped."
            )
            continue
        mapped = [by_ref[ref] for ref in refs if ref in by_ref]
        if len(mapped) != len(refs):
            limitations.append(
                f"{_source_url(record)}: assemblage {assemblage_id} skipped unresolved members."
            )
            continue
        assemblages.append(
            Assemblage(
                assemblage_id=assemblage_id,
                label=label,
                description=str(raw.get("description") or ""),
                component_ids=mapped,
                parent_ids=[str(item) for item in raw.get("parent_ids") or []],
                overlaps_with=[str(item) for item in raw.get("overlaps_with") or []],
                evidence_ids=evidence,
                source_ids=[_source_url(record)],
                provenance={"raw_assemblage_id": assemblage_id},
                assertion_kind=str(raw.get("assertion_kind") or "model-derived"),  # type: ignore[arg-type]
                valid_from=raw.get("valid_from"),
                valid_to=raw.get("valid_to"),
            )
        )


def _add_record(
    record: Mapping[str, Any],
    *,
    components: list[KnotComponent],
    relations: list[KnotRelation],
    assemblages: list[Assemblage],
    limitations: list[str],
) -> None:
    """Add one analysed record's evidenced components, relations and explicit assemblages."""
    analysis = record.get("analysis")
    if not isinstance(analysis, Mapping):
        limitations.append(f"{_source_url(record)}: no analysis section; no components derived.")
        return
    by_ref: dict[str, str] = {}
    _add_object_components(record, analysis, components, by_ref, limitations)
    _add_media_components(record, analysis, components, by_ref, limitations)
    _add_knot_relations(record, analysis, relations, by_ref, limitations)
    _add_knot_assemblages(record, analysis, assemblages, by_ref, limitations)


def build_knot(records: Any, *, project_id: str) -> KnotAnalysis:
    """Build a thin, evidence-only knot.

    Only fields that already exist in completed analysis output are read.  A
    missing evidence id means the item is skipped and recorded as a limitation,
    not promoted into a component.  Explicit ``analysis.assemblages`` objects
    are the only source of membership; the builder does not invent a grouping
    from a topic cluster or an embedding.
    """
    components: list[KnotComponent] = []
    relations: list[KnotRelation] = []
    assemblages: list[Assemblage] = []
    limitations: list[str] = ["Stage 3 deterministic mapping; no LLM interpretation was applied."]

    for record in _records(records):
        _add_record(
            record,
            components=components,
            relations=relations,
            assemblages=assemblages,
            limitations=limitations,
        )
    if not components:
        limitations.append("No evidenced components were available in the selected records.")
    return KnotAnalysis(
        project_id=project_id,
        components=components,
        relations=relations,
        assemblages=assemblages,
        limitations=list(dict.fromkeys(limitations)),
    )
