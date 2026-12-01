"""Persistence for phase 2: one SQLite row per source and step (#675)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .models import Phase1Handoff, StepResult, StepStatus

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


class DiscourseStore:
    """A separate phase-2 store; it never writes to a phase-1 or legacy database."""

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

    def save(self, item: Phase1Handoff, result: StepResult, *, updated_at: str) -> None:
        with self._connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO step_results"
                " (project_id, source_id, step, status, output, error, reason, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    item.project_id,
                    item.source_id,
                    result.step,
                    result.status.value,
                    json.dumps(result.output, ensure_ascii=False, sort_keys=True),
                    result.error,
                    result.reason,
                    updated_at,
                ),
            )

    def completed(self, item: Phase1Handoff, step: str) -> bool:
        with self._connection() as db:
            row = db.execute(
                "SELECT status FROM step_results WHERE project_id = ? AND source_id = ? AND step = ?",
                (item.project_id, item.source_id, step),
            ).fetchone()
        return bool(row) and row["status"] == StepStatus.DONE.value
