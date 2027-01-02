"""Convert a scraped item into a record with its original text and media references."""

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
from ..research_record import ensure_research_layers
from .missing_values import _none_if_blank, _scalar


def from_cyborganthropology(record: Mapping[str, Any]) -> CanonicalRecord:
    """Adapt the public CyborgAnthropology ScrapedItem contract losslessly."""
    media: list[MediaReference] = []
    if record.get("local_file") or record.get("allas_file"):
        media.append(
            MediaReference(
                kind="file",
                url="",
                local_ref=_none_if_blank(record.get("local_file")),
                object_ref=_none_if_blank(record.get("allas_file")),
            )
        )
    raw_payload = record.get("scraper_json")
    raw_ref = _none_if_blank(record.get("scraper_file"))
    canonical = CanonicalRecord(
        source_url=_scalar(record.get("scraper_url")),
        raw_capture=RawCaptureSection(
            ref=raw_ref,
            payload=raw_payload,
            content_type="application/json" if raw_payload is not None else None,
            metadata={"preservation": "legacy-cyborganthropology"},
        ),
        source=SourceSection(
            source_type=_scalar(record.get("scraper_type")),
            collection_method=_scalar(record.get("source_type")),
            collector=_scalar(record.get("collector_id")),
            raw_metadata=dict(raw_payload or {}),
            raw_ref=raw_ref,
        ),
        content=ContentSection(text=_scalar(record.get("scraper_text")), media_references=media),
        legacy={"research_note_present": bool(record.get("research_note"))},
    )
    return ensure_research_layers(canonical)
