"""Keep the complete media evidence for each document in identifier order."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from ..multimodal.evidence import MultimodalEvidenceBundle


def write_multimodal_jsonl(records: Iterable[MultimodalEvidenceBundle], path: str | Path) -> None:
    """Keep the complete media evidence for each document in identifier order."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for record in sorted(records, key=lambda item: item.document_id):
            handle.write(record.model_dump_json())
            handle.write("\n")
