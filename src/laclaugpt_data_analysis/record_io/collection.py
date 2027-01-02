"""Convert collection handoffs into records while retaining source identifiers and provenance."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..canonical import (
    CanonicalRecord,
    ContentSection,
    MediaReference,
    RawCaptureSection,
    SourceSection,
)
from ..models import Provenance
from ..research_record import ensure_research_layers
from ..schema_version import normalize_schema_version
from .missing_values import _none_if_blank, _scalar


def _collection_provenance(values: Any) -> list[Provenance]:
    result: list[Provenance] = []
    for item in values or []:
        if not isinstance(item, Mapping):
            continue
        if item.get("method"):
            result.append(Provenance.model_validate(item))
            continue
        result.append(
            Provenance(
                provenance_id=_scalar(item.get("provenance_id"))
                or Provenance(method="collection").provenance_id,
                method=_scalar(item.get("collector") or item.get("module")) or "collection",
                model_version=_none_if_blank(
                    item.get("collector_version") or item.get("module_version")
                ),
                created_at=item.get("captured_at"),
                metadata={"stage": "collection", **dict(item)},
            )
        )
    return result


def _collection_native_ids(record: Mapping[str, Any]) -> dict[str, str]:
    """Collection 1.0 names this ``native_ids``; 1.1+ uses ``source_native_ids``.

    Accept either so source-native identifiers survive the boundary — losing them
    would detach a record from its platform identity (issue #75).
    """
    values = record.get("source_native_ids") or record.get("native_ids") or {}
    return {str(key): str(value) for key, value in dict(values).items()}


def _collection_provenance_values(record: Mapping[str, Any]) -> list[Any]:
    """Collection 1.0 emits a provenance *mapping*; 1.1+ emits a list of mappings."""
    values = record.get("provenance")
    if isinstance(values, Mapping):
        return [dict(values)]
    if isinstance(values, list):
        return list(values)
    # A flat record may carry the collector fields at the top level instead.
    inline = {
        key: record[key]
        for key in ("collector", "collector_version", "collection_method", "run_id", "captured_at")
        if record.get(key)
    }
    return [inline] if inline else []


def from_collection_record(record: Mapping[str, Any]) -> CanonicalRecord:
    """Adapt Collection 1.0/1.1 dictionaries without dropping raw or researcher layers.

    Normalisation of the shared cross-module shapes (media ``media_type``/``ref``,
    frame ``frame_timestamp_seconds``, transcript/OCR ids) is delegated to
    ``normalize_schema_version`` — the single implementation of that contract.
    Re-validating the layers here is what let the two repositories disagree about
    the same bytes (issue #75).
    """
    if isinstance(record.get("source"), Mapping):
        prepared = dict(record)
        # Collection also emits transport/routing metadata alongside canonical
        # record content. These keys are useful for delivery and provenance, but
        # are not Analysis CanonicalRecord fields. Preserve them under legacy
        # before strict validation rather than weakening extra="forbid" (#75, #309).
        envelope = prepared.pop("handoff", None)
        routing = {
            key: prepared.pop(key)
            for key in ("collection_id", "arena", "run_id")
            if key in prepared
        }
        prepared["source_native_ids"] = _collection_native_ids(record)
        prepared["provenance"] = _collection_provenance_values(record)
        if envelope or routing:
            prepared.setdefault("legacy", {})
            if isinstance(prepared["legacy"], Mapping):
                legacy = dict(prepared["legacy"])
                if envelope:
                    legacy["collection_handoff"] = dict(envelope)
                if routing:
                    legacy["collection_routing"] = routing
                prepared["legacy"] = legacy
        canonical = normalize_schema_version(prepared)
        if not (canonical.raw_capture and canonical.raw_capture.ref):
            source_data = dict(record.get("source") or {})
            canonical.raw_capture = RawCaptureSection.model_validate(
                record.get("raw_capture")
                or {
                    "ref": source_data.get("raw_ref"),
                    "payload": None,
                    "metadata": {"preservation": "collection-legacy-reference-only"},
                }
            )
        return ensure_research_layers(canonical)

    source_url = _scalar(record.get("source_url"))
    document_id = _scalar(record.get("document_id"))
    media = [
        MediaReference(
            kind=_scalar(item.get("kind")),
            url=_scalar(item.get("url")),
            object_ref=_none_if_blank(item.get("object_ref")),
            checksum=_none_if_blank(item.get("checksum")),
            metadata={"media_index": item.get("media_index", 0)},
        )
        for item in (record.get("media_references") or [])
    ]
    raw_ref = _none_if_blank(record.get("raw_ref"))
    collection_prov = dict(record.get("collection_provenance") or {})
    provenance = _collection_provenance([collection_prov] if collection_prov else [])
    canonical = CanonicalRecord(
        source_url=source_url,
        source_native_ids={"document_id": document_id} if document_id else {},
        raw_capture=RawCaptureSection(
            ref=raw_ref,
            payload=record.get("raw_payload"),
            metadata={"preservation": "legacy-collection-adapter"},
        ),
        source=SourceSection(
            platform=_scalar(record.get("platform")),
            author=_scalar(record.get("author")),
            author_fullname=_scalar(record.get("author_fullname")),
            language=_scalar(record.get("language")),
            parent_source_url=_none_if_blank(record.get("parent_source_url")),
            raw_ref=raw_ref,
            raw_metadata={"engagement": record.get("engagement") or {}},
        ),
        content=ContentSection(
            text=_scalar(record.get("text")),
            language=_none_if_blank(record.get("language")),
            media_references=media,
        ),
        provenance=provenance,
    )
    return ensure_research_layers(canonical)
