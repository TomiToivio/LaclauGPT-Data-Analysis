"""Apply the public projection to each input before writing any of its fields."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from ..ai26_arena_boundary import public_projection
from ..canonical import CanonicalRecord


def write_public_projection_jsonl(
    records: Iterable[CanonicalRecord | dict],
    path: str | Path,
) -> int:
    """Write the public, aggregate-safe view used outside the restricted store.

    This is deliberately separate from :func:`write_research_bundle`: the
    researcher bundle keeps canonical identity and evidence, while this writer
    calls :func:`ai26_arena_boundary.public_projection` for every row.  It
    returns the number of rows written so a caller can compare it with the
    restricted input count and surface a mismatch.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(public_projection(record), ensure_ascii=False, sort_keys=True))
            handle.write("\n")
            count += 1
    return count
