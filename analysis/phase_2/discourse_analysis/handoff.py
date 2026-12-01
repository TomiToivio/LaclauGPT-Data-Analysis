"""Read a phase-1 result into the plain phase-2 handoff (#675).

Phase 2 must be runnable on a different machine from phase 1. The handoff is
therefore a narrow read of phase 1's SQLite table — it imports no phase-1
module, starts no model and copies only the persisted description, source text
and available modes.

This is deliberately not a migration: the phase-1 database remains the source
of truth and is opened read-only.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import Phase1Handoff


class HandoffError(ValueError):
    """The phase-1 record is missing or does not contain an analysis."""


def _outputs(connection: sqlite3.Connection, project_id: str, source_id: str) -> dict[str, dict]:
    rows = connection.execute(
        "SELECT step, status, output FROM step_results WHERE project_id = ? AND source_id = ?",
        (project_id, source_id),
    ).fetchall()
    result: dict[str, dict] = {}
    for row in rows:
        if row["status"] != "done":
            continue
        try:
            value = json.loads(row["output"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise HandoffError(f"phase-1 output for {row['step']} is not JSON") from exc
        if isinstance(value, dict):
            result[row["step"]] = value
    return result


def from_phase1(
    path: str | Path,
    *,
    project_id: str,
    source_id: str,
) -> Phase1Handoff:
    """Read one completed phase-1 source as a phase-2 handoff.

    Raises ``HandoffError`` when the database lacks the expected phase-1 table,
    the source has no completed social-semiotic analysis, or the stored output is
    malformed. The caller can then record the skip/failure instead of sending an
    empty description to a text model.
    """
    database = Path(path)
    if not database.is_file():
        raise HandoffError(f"phase-1 database not found: {database}")
    try:
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise HandoffError(f"cannot open phase-1 database: {exc}") from exc
    connection.row_factory = sqlite3.Row
    try:
        outputs = _outputs(connection, project_id, source_id)
    except sqlite3.Error as exc:
        raise HandoffError(f"cannot read phase-1 results: {exc}") from exc
    finally:
        connection.close()

    analysis = str((outputs.get("social_semiotics") or {}).get("analysis") or "").strip()
    if not analysis:
        raise HandoffError(f"no completed social_semiotics analysis for {project_id}/{source_id}")
    preprocess = outputs.get("preprocess") or {}
    postprocess = outputs.get("postprocess") or {}
    modes = postprocess.get("modes_available") or []
    return Phase1Handoff(
        source_id=source_id,
        project_id=project_id,
        social_semiotics=analysis,
        text=str(preprocess.get("text") or ""),
        modes_available=[str(mode) for mode in modes],
        transcript=str(preprocess.get("transcript") or ""),
        image_description=str((outputs.get("multimodal_analysis") or {}).get("description") or ""),
        video_description=str((outputs.get("video_analysis") or {}).get("description") or ""),
    )
