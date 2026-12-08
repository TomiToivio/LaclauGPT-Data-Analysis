"""Optional Stage 3 label normalization through the shared merge registry (#758)."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..merge_registry import MergeRegistry


@dataclass(frozen=True, slots=True)
class NormalizedSnapshot:
    records: tuple[dict[str, Any], ...]
    resolutions: tuple[dict[str, Any], ...]
    unresolved: tuple[dict[str, Any], ...]
    status: str


_FIELDS = ("entities", "signifiers", "nodal_points", "floating_signifiers", "collective_subjects")


def _items(record: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    analysis = record.get("analysis")
    if not isinstance(analysis, Mapping):
        return []
    out: list[tuple[str, dict[str, Any]]] = []
    for field in _FIELDS:
        for item in analysis.get(field) or []:
            if isinstance(item, dict):
                out.append((field, item))
    return out


def normalize_snapshot(
    records: Sequence[Mapping[str, Any]],
    *,
    registry: MergeRegistry | None,
) -> NormalizedSnapshot:
    """Apply only settled registry decisions, retaining the raw label.

    A missing registry returns the originals unchanged with ``status="disabled"``.
    ``proposed``, ``rejected``, ambiguous/review and unresolved decisions never
    rewrite a label; they are listed so a human can decide.
    """
    copied = tuple(copy.deepcopy(dict(record)) for record in records)
    if registry is None:
        return NormalizedSnapshot(copied, (), (), "disabled")

    resolutions: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for record in copied:
        source_url = str(record.get("source_url") or "")
        source_value = record.get("source")
        source: Mapping[str, Any] = source_value if isinstance(source_value, Mapping) else {}
        content_value = record.get("content")
        content: Mapping[str, Any] = content_value if isinstance(content_value, Mapping) else {}
        country = str(source.get("country") or "")
        language = str(source.get("language") or content.get("language") or "")
        platform = str(source.get("platform") or "")
        for field, item in _items(record):
            label = str(item.get("label") or "").strip()
            if not label:
                continue
            category = (
                "person"
                if field == "entities" and str(item.get("entity_type") or "").casefold() == "person"
                else "entity"
            )
            resolution = registry.resolve(
                category,
                label,
                country=country,
                language=language,
                source=platform,
            )
            if resolution.applies:
                item["raw_label"] = label
                item["label"] = resolution.canonical_label
                item["normalization"] = resolution.as_metadata()
                resolutions.append(
                    {
                        "source_url": source_url,
                        "field": field,
                        "raw_label": label,
                        "canonical_label": resolution.canonical_label,
                        "status": resolution.status,
                        "registry_sha256": resolution.registry_sha256,
                    }
                )
            elif resolution.status in {"unresolved", "review"} or resolution.status in {
                "proposed",
                "rejected",
            }:
                unresolved.append(
                    {
                        "source_url": source_url,
                        "field": field,
                        "raw_label": label,
                        "status": resolution.status,
                        "registry_sha256": resolution.registry_sha256,
                    }
                )
    return NormalizedSnapshot(copied, tuple(resolutions), tuple(unresolved), "applied")
