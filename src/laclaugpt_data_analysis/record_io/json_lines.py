"""Read and write full canonical records, one JSON object per line in input order."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from ..canonical import CanonicalRecord
from ..research_record import ensure_research_layers
from ..schema_version import normalize_schema_version


def record_to_json(record: CanonicalRecord) -> str:
    """Synchronize research layers and serialize one record with stable key order."""
    ensure_research_layers(record)
    return json.dumps(record.canonical_dict(), ensure_ascii=False, sort_keys=True)


def record_from_json(payload: str) -> CanonicalRecord:
    """Validate a JSON record and upgrade supported older versions."""
    return normalize_schema_version(json.loads(payload))


def write_jsonl(path: str | Path, records: Iterable[CanonicalRecord]) -> None:
    """Write all observations, including repeated source URLs."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(record_to_json(record) + "\n")


def read_jsonl(path: str | Path) -> list[CanonicalRecord]:
    """Read nonempty lines in file order. A missing file returns an empty list."""
    source = Path(path)
    if not source.exists():
        return []
    return [
        record_from_json(line) for line in source.read_text(encoding="utf-8").splitlines() if line
    ]
