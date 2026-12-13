"""Noopunk Qwen phase-2 -> AI26 ledger exporter (#898)."""

from __future__ import annotations

import json
import sqlite3

import pytest
from tools.export_noopunk_results import build_documents, fingerprint, write_documents


def _phase2(path, rows):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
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
    )
    conn.execute("DELETE FROM step_results")
    for row in rows:
        conn.execute(
            "INSERT INTO step_results"
            " (project_id, source_id, step, status, output, error, reason, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            row,
        )
    conn.commit()
    conn.close()


def _sample_analysis() -> dict:
    return {
        "nodal_points": [{"label": "the people", "evidence": "quote"}],
        "antagonisms": [{"us": "the people", "them": "the elite"}],
    }


def test_build_documents_maps_done_discourse_rows(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps(_sample_analysis()),
                "",
                "",
                "2026-12-12T10:00:00Z",
            ),
            (
                "ai26",
                "https://x.example/2",
                "discourse_analysis",
                "failed",
                "",
                "boom",
                "parse_error",
                "2026-12-12T10:05:00Z",
            ),
            (
                "ai26",
                "https://x.example/3",
                "social_semiotics",
                "done",
                json.dumps({"modes": ["writing"]}),
                "",
                "",
                "2026-12-12T10:06:00Z",
            ),
        ],
    )
    docs = build_documents(db, run_id="ai26-noopunk-qwen-1")
    assert [d["source_url"] for d in docs] == ["https://x.example/1"]
    doc = docs[0]
    assert doc["project_id"] == "ai26"
    assert doc["run_id"] == "ai26-noopunk-qwen-1"
    assert doc["result"]["analysis"] == _sample_analysis()
    assert doc["provenance"]["machine"] == "noopunk"
    assert doc["provenance"]["model"] == "qwen3.8-flash"
    assert "created_at" in doc


def test_fingerprint_ignores_nothing_and_is_stable():
    a = {"x": [1, 2, 3], "y": "text"}
    b = {"y": "text", "x": [1, 2, 3]}
    assert fingerprint({"output": a}) == fingerprint({"output": b})
    assert fingerprint({"output": a}) != fingerprint({"output": {**a, "y": "other"}})


class _FakeResults:
    def __init__(self):
        self.docs = []
        self.next_id = 1

    def find_one(self, query, projection=None):
        for d in self.docs:
            if (
                d.get("project_id") == query.get("project_id")
                and d.get("run_id") == query.get("run_id")
                and d.get("source_url") == query.get("source_url")
                and "superseded_by" not in d
            ):
                return {
                    "_id": d["_id"],
                    "idempotency_key": d.get("idempotency_key"),
                    "generation_fingerprint": d.get("generation_fingerprint"),
                }
        return None

    def update_one(self, filt, upd):
        for d in self.docs:
            if d.get("_id") == filt["_id"]:
                d["superseded_by"] = upd["$set"]["superseded_by"]
                return

    def insert_one(self, doc):
        doc["_id"] = self.next_id
        self.next_id += 1
        self.docs.append(doc)
        return type("Result", (), {"inserted_id": doc["_id"]})()


def test_write_documents_inserts_once_and_skips_same_fingerprint(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps(_sample_analysis()),
                "",
                "",
                "2026-12-12T10:00:00Z",
            )
        ],
    )
    docs = build_documents(db, run_id="r1")
    fake = _FakeResults()

    first = write_documents(fake, docs)
    second = write_documents(fake, docs)

    assert first == {"current": 1, "superseded": 0, "skipped": 0}
    assert second == {"current": 0, "superseded": 0, "skipped": 1}
    assert len(fake.docs) == 1
    assert "superseded_by" not in fake.docs[0]


def test_write_documents_supersedes_changed_content(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps({"old": True}),
                "",
                "",
                "2026-12-12T10:00:00Z",
            )
        ],
    )
    fake = _FakeResults()
    first = write_documents(fake, build_documents(db, run_id="r1"))

    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps({"old": False}),
                "",
                "",
                "2026-12-12T11:00:00Z",
            )
        ],
    )
    second = write_documents(fake, build_documents(db, run_id="r1"))

    assert first["current"] == 1
    assert second == {"current": 1, "superseded": 1, "skipped": 0}
    current = [d for d in fake.docs if "superseded_by" not in d]
    assert len(current) == 1
    assert current[0]["result"]["analysis"] == {"old": False}


def test_only_explicit_ai26_rows_are_decoded(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(db, [
        (project, "same", "discourse_analysis", "done", output, "", "", "now")
        for project, output in [
            ("ai26", json.dumps(_sample_analysis())),
            ("other", "unreadable"),
            ("", "unreadable"),
            ("AI26", "unreadable"),
        ]
    ])
    docs = build_documents(db, run_id="synthetic")
    assert len(docs) == 1
    assert docs[0]["result"]["analysis"] == _sample_analysis()
    with pytest.raises(ValueError, match="ai26"):
        build_documents(db, run_id="synthetic", project_id="other")


def test_writer_checks_entire_batch_before_first_write():
    fake = _FakeResults()
    with pytest.raises(ValueError, match="ai26"):
        write_documents(fake, iter([{"project_id": "ai26"}, {"project_id": "other"}]))
    assert fake.docs == []
