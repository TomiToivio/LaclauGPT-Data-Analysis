"""Persistence for phase 1: one SQLite file, one row per source and step (#675).

The issue asks for results to be persisted "so that each phase can run independently and resume without
repeating successful work", with the new contract isolated from the legacy production writes. So: a small
SQLite table of step results, keyed by `(project_id, source_id, step)`, and no connection to the old
MongoDB handoff until a migration is validated.

Why a table of steps rather than a row per source: resuming is a question about one step ("has
`video_analysis` run for this source?"), and a per-step row answers it without deserialising everything.
It also makes a retried step idempotent — the row is replaced, not appended.

The store stores JSON. It does not interpret outputs, and it never writes to the legacy collections.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .models import STEPS, Phase1Result, SourceItem, StepResult, StepStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS step_results (
    project_id TEXT NOT NULL,
    source_id  TEXT NOT NULL,
    step       TEXT NOT NULL,
    status     TEXT NOT NULL,
    output     TEXT NOT NULL,
    error      TEXT NOT NULL DEFAULT '',
    reason     TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, source_id, step)
);
"""


class Phase1Store:
    """A durable record of what phase 1 has done, per source and step."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def save(self, item: SourceItem, result: StepResult, *, updated_at: str) -> None:
        """Write one step result, replacing any earlier result for the same source and step."""
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT status, output, error, reason FROM step_results"
                " WHERE project_id = ? AND source_id = ? AND step = ?",
                (item.project_id, item.source_id, result.step),
            ).fetchone()
            payload = json.dumps(result.output, ensure_ascii=False, sort_keys=True)
            if old is None or tuple(old) != (
                result.status.value,
                payload,
                result.error,
                result.reason,
            ):
                # A changed upstream result makes dependent checkpoints stale. Keep the
                # independent video description when only the still-image step changes.
                downstream = STEPS[STEPS.index(result.step) + 1 :]
                if result.step == "multimodal_analysis":
                    downstream = ("social_semiotics", "postprocess")
                for step in downstream:
                    db.execute(
                        "DELETE FROM step_results WHERE project_id = ? AND source_id = ? AND step = ?",
                        (item.project_id, item.source_id, step),
                    )
            db.execute(
                "INSERT OR REPLACE INTO step_results"
                " (project_id, source_id, step, status, output, error, reason, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item.project_id,
                    item.source_id,
                    result.step,
                    result.status.value,
                    payload,
                    result.error,
                    result.reason,
                    updated_at,
                ),
            )

    def results(self, item: SourceItem) -> Phase1Result:
        """Everything already recorded for one source, in step order."""
        result = Phase1Result(source_id=item.source_id, project_id=item.project_id)
        with self._connection() as db:
            rows = db.execute(
                "SELECT step, status, output, error, reason FROM step_results"
                " WHERE project_id = ? AND source_id = ?",
                (item.project_id, item.source_id),
            ).fetchall()
        for row in rows:
            result.record(
                StepResult(
                    step=row["step"],
                    status=StepStatus(row["status"]),
                    output=json.loads(row["output"]),
                    error=row["error"],
                    reason=row["reason"],
                )
            )
        return result

    def completed(self, item: SourceItem, step: str) -> bool:
        """True when this step already finished successfully for this source."""
        with self._connection() as db:
            row = db.execute(
                "SELECT status FROM step_results WHERE project_id = ? AND source_id = ? AND step = ?",
                (item.project_id, item.source_id, step),
            ).fetchone()
        return bool(row) and row["status"] == StepStatus.DONE.value
