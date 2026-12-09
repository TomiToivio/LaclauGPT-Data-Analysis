"""Persisted output for entity linking: evidence and provenance travel with every link (#833).

A link result is only usable downstream if it can be checked. That means five things travel together and are
never reconstructed from context:

* the **mention** as extracted (surface, offsets, language, source revision, evidence id);
* the **decision** — linked entity, method, score, margin, or the abstention and its reason;
* the **candidates** the decision was made against, so a reviewer can see what it was not;
* the **provenance** — which producer, which registry version, which adapters and snapshots;
* the **review state**, which is the only thing that may authorise the link to become an identity in a graph.

An abstention is written, not dropped. A file that contains only successful links cannot be used to measure how
often the linker refused, and refusal rate is the honest headline for this layer.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .entities import Mention
from .linking import LinkResult


class LinkProvenance(BaseModel):
    """Where a linking decision came from."""

    producer: str
    registry_version: str
    adapters: tuple[str, ...] = ()
    snapshots: tuple[str, ...] = ()
    config_digest: str = ""
    run_id: str = ""


class EntityLinkRecord(BaseModel):
    """One mention, the decision made about it, and the evidence for both."""

    schema_version: str = "entity-links-1"
    project_id: str
    mention: Mention
    entity_id: str | None
    method: Literal["exact", "alias", "fuzzy", "abstained", "nil"]
    score: float = 0.0
    margin: float = 0.0
    candidates: tuple[dict[str, object], ...] = ()
    reason: str = ""
    review_status: Literal["proposed", "approved", "rejected", "abstained"] = "proposed"
    provenance: LinkProvenance
    recorded_at: datetime = Field(default_factory=lambda: datetime.now().astimezone())

    @property
    def is_abstention(self) -> bool:
        return self.entity_id is None


def to_records(
    mentions: list[Mention],
    results: list[LinkResult],
    *,
    project_id: str,
    provenance: LinkProvenance,
) -> list[EntityLinkRecord]:
    """Pair mentions with their results, refusing a misaligned pair rather than guessing at one."""
    if len(mentions) != len(results):
        raise ValueError(
            f"{len(mentions)} mentions but {len(results)} results: a record cannot be built from a partial pairing"
        )
    records: list[EntityLinkRecord] = []
    for mention, result in zip(mentions, results, strict=True):
        if mention.mention_id != result.mention_id:
            raise ValueError(
                f"mention {mention.mention_id} paired with result {result.mention_id}: the pairing is not aligned"
            )
        records.append(
            EntityLinkRecord(
                project_id=project_id,
                mention=mention,
                entity_id=result.entity_id,
                method=result.method,  # type: ignore[arg-type]
                score=result.score,
                margin=result.margin,
                candidates=tuple(
                    {"entity_id": c.entity_id, "name": c.name, "score": c.score}
                    for c in result.candidates
                ),
                reason=result.reason,
                review_status="abstained" if result.method == "abstained" else "proposed",
                provenance=provenance,
            )
        )
    return records


def config_digest(payload: dict[str, object]) -> str:
    """A stable digest of the settings a run used, so two runs can be compared honestly."""
    return (
        "sha256:"
        + hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()[:16]
    )


def write_records(records: list[EntityLinkRecord], path: str) -> dict[str, object]:
    """Write JSONL. Returns a manifest with the abstention count, which is the number that matters."""
    from pathlib import Path

    target = Path(path)
    if target.exists() and target.is_dir():
        raise ValueError(f"{target} is a directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(record.model_dump_json() + "\n")
    return {
        "path": str(target),
        "records": len(records),
        "linked": sum(1 for r in records if r.entity_id),
        "abstained": sum(1 for r in records if r.is_abstention),
        "requires_review": sum(1 for r in records if r.review_status == "proposed"),
    }
