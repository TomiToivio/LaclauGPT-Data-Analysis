"""Resolve the canonical object references a record names (s3:// or local), plus the small helpers that read dotted fields."""

from __future__ import annotations

import hashlib
from typing import Any

# A record may name its object under any of these canonical locations. The order
# is deliberate: a normalised media reference wins over a raw metadata string.
MEDIA_REFERENCE_FIELDS = ("object_ref",)
OBJECT_REF_FIELDS = (
    "source.raw_metadata.object_ref",
    "source.raw_ref",
    "raw_capture.ref",
)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _dotted(payload: Any, dotted: str) -> Any:
    current = payload
    for part in dotted.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        else:
            current = getattr(current, part, None)
        if current is None:
            return None
    return current


def object_references(record: Any, *, prefix: str = "") -> list[str]:
    """Collect object references a record declares, in deterministic order."""
    payload = record.model_dump(mode="json") if hasattr(record, "model_dump") else record
    refs: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value.strip():
            refs.append(value.strip())

    for dotted in (f"{prefix}{name}" for name in OBJECT_REF_FIELDS):
        add(_dotted(payload, dotted.rstrip(".") if prefix else dotted))

    for ref in _dotted(payload, "content.media_references") or []:
        if isinstance(ref, dict):
            for name in MEDIA_REFERENCE_FIELDS:
                add(ref.get(name))
    for ref in _dotted(payload, "content.file_references") or []:
        add(ref)
    for frame in _dotted(payload, "content.frames") or []:
        if isinstance(frame, dict):
            add(frame.get("media_ref"))

    # Preserve first-seen order while removing duplicates.
    seen: set[str] = set()
    unique: list[str] = []
    for ref in refs:
        if ref not in seen:
            seen.add(ref)
            unique.append(ref)
    return unique
