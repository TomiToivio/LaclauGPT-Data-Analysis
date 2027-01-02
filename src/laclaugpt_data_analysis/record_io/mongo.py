"""Translate canonical records to and from MongoDB documents without connecting to a server."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..canonical import CanonicalRecord
from ..research_record import ensure_research_layers
from ..schema_version import normalize_schema_version


def to_mongo_document(record: CanonicalRecord) -> dict[str, Any]:
    """Mongo document contains all four layers. `_id` is never source identity."""
    ensure_research_layers(record)
    return record.canonical_dict()


def from_mongo_document(document: Mapping[str, Any]) -> CanonicalRecord:
    """Discard the database-local key and retain the original source identity."""
    payload = {key: value for key, value in document.items() if key != "_id"}
    return ensure_research_layers(normalize_schema_version(payload))
