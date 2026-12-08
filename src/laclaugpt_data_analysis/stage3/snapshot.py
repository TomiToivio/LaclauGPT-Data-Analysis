"""Immutable Stage 3 input snapshot and manifest (#758)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable

STAGE3_VERSION = "0.1.0"


class SnapshotError(ValueError):
    """A completed-output input cannot be trusted or reproduced."""


@dataclass(frozen=True, slots=True)
class Stage3Snapshot:
    project_id: str
    records: tuple[dict[str, Any], ...]
    digest: str
    record_count: int
    source_ids: tuple[str, ...]
    input_path: str

    def manifest(self, *, run_id: str = "") -> dict[str, Any]:
        return {
            "schema_version": "stage3-snapshot-v1",
            "stage3_version": STAGE3_VERSION,
            "project_id": self.project_id,
            "run_id": run_id,
            "input_path": self.input_path,
            "input_digest": self.digest,
            "record_count": self.record_count,
            "source_ids": list(self.source_ids),
            "created_at": datetime.now(UTC).isoformat(),
        }


def _digest(records: Iterable[dict[str, Any]]) -> str:
    payload = "\n".join(
        json.dumps(record, ensure_ascii=False, sort_keys=True, default=str) for record in records
    )
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SnapshotError(f"{path.name}:{number}: not JSON ({exc})") from exc
        if not isinstance(payload, dict):
            raise SnapshotError(f"{path.name}:{number}: record is not an object")
        if not str(payload.get("source_url") or "").strip():
            raise SnapshotError(f"{path.name}:{number}: missing canonical source_url")
        records.append(payload)
    if not records:
        raise SnapshotError(f"snapshot is empty: {path}")
    return records


def load_snapshot(
    path: str | Path,
    *,
    project_id: str,
    source_ids: Iterable[str] | None = None,
) -> Stage3Snapshot:
    """Load completed records once, preserving their exact JSON objects."""
    target = Path(path)
    if not target.is_file():
        raise SnapshotError(f"snapshot input not found: {target}")
    records = _read_jsonl(target)
    wanted = tuple(str(value) for value in (source_ids or ()) if str(value))
    if wanted:
        wanted_set = set(wanted)
        records = [record for record in records if record["source_url"] in wanted_set]
        missing = sorted(wanted_set - {record["source_url"] for record in records})
        if missing:
            raise SnapshotError(f"requested source ids not found: {missing}")
    return Stage3Snapshot(
        project_id=project_id,
        records=tuple(records),
        digest=_digest(records),
        record_count=len(records),
        source_ids=tuple(record["source_url"] for record in records),
        input_path=str(target),
    )


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_manifest(
    snapshot: Stage3Snapshot,
    output_dir: str | Path,
    *,
    run_id: str = "",
    extra: dict[str, Any] | None = None,
) -> Path:
    """Write or verify the run manifest.

    Reusing an output run id with different input bytes is refused.  The same
    input is a no-op, which makes retries idempotent rather than duplicating a
    derived artefact.
    """
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "manifest.json"
    payload = {**snapshot.manifest(run_id=run_id), **(extra or {})}
    if path.is_file():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if (
            run_id
            and str(existing.get("run_id") or "") == run_id
            and existing.get("input_digest") != snapshot.digest
        ):
            raise SnapshotError(
                "output_run_id is already bound to a different input digest; "
                "use a new output run id"
            )
        if existing.get("input_digest") == snapshot.digest:
            return path
    _atomic_write(path, json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    return path
