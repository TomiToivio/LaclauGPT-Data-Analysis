"""Phase-2 handoff tests: read phase 1 without importing it (#675)."""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from discourse_analysis import HandoffError, from_phase1  # noqa: E402

SCHEMA = """
CREATE TABLE step_results (
    project_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    step TEXT NOT NULL,
    status TEXT NOT NULL,
    output TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_id, source_id, step)
)
"""


def phase1_db(path, *, project="ai26", source="s1", with_analysis=True) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    rows = [
        ("preprocess", '{"text": "The original source text."}'),
        ("postprocess", '{"modes_available": ["text"]}'),
    ]
    if with_analysis:
        rows.append(
            (
                "social_semiotics",
                '{"analysis": "A human-readable semiotic description of the item."}',
            )
        )
    for step, output in rows:
        connection.execute(
            "INSERT INTO step_results (project_id, source_id, step, status, output, updated_at)"
            " VALUES (?, ?, ?, 'done', ?, '2026-12-01T00:00:00+00:00')",
            (project, source, step, output),
        )
    connection.commit()
    connection.close()


def test_a_completed_phase1_row_becomes_a_plain_handoff(tmp_path) -> None:
    path = tmp_path / "phase1.sqlite3"
    phase1_db(path)
    item = from_phase1(path, project_id="ai26", source_id="s1")
    assert item.source_id == "s1"
    assert item.project_id == "ai26"
    assert item.text == "The original source text."
    assert item.social_semiotics.startswith("A human-readable")
    assert item.modes_available == ["text"]


def test_a_missing_analysis_is_an_explicit_handoff_error(tmp_path) -> None:
    path = tmp_path / "phase1.sqlite3"
    phase1_db(path, with_analysis=False)
    with pytest.raises(HandoffError, match="no completed social_semiotics"):
        from_phase1(path, project_id="ai26", source_id="s1")


def test_a_missing_database_is_an_explicit_handoff_error(tmp_path) -> None:
    with pytest.raises(HandoffError, match="not found"):
        from_phase1(tmp_path / "missing.sqlite3", project_id="ai26", source_id="s1")


def test_project_isolation_is_preserved_by_the_read(tmp_path) -> None:
    path = tmp_path / "phase1.sqlite3"
    phase1_db(path, project="ai26", source="same")
    # Write a second project into the same database.
    connection = sqlite3.connect(path)
    connection.execute(
        "INSERT INTO step_results (project_id, source_id, step, status, output, updated_at)"
        " VALUES (?, ?, ?, 'done', ?, '2026-12-01T00:00:00+00:00')",
        ("ep24", "same", "social_semiotics", json.dumps({"analysis": "EP24 description."})),
    )
    connection.commit()
    connection.close()
    item = from_phase1(path, project_id="ep24", source_id="same")
    assert item.social_semiotics == "EP24 description."
