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
    """The phase-2 discourse output shape: a markdown narrative plus prompt provenance."""
    return {
        "analysis": "# 1. POLITICAL SITUATION\n\nA synthetic narrative.",
        "evidence_modes": ["text"],
        "prompt_id": "ai26.discourse.stage2",
        "prompt_path": "prompts/stage2.md",
        "prompt_sha256": "0" * 64,
        "prompt_version": "stage2-2026-12",
    }


def _record(url: str = "https://x.example/1", *, text: str = "A synthetic source text.") -> dict:
    """The record the collection leg stored: the result envelope is built from this."""
    return {
        "_id": "synthetic-object-id",
        "schema_version": "1.1.0",
        "source_url": url,
        "content": {"text": text, "title": "Synthetic", "language": "fi"},
        "source": {"platform": "rss", "author": "Synthetic"},
        "evidence": [
            {"evidence_id": "nodal_point:1:evidence:1", "kind": "llm_proposed_source_evidence"}
        ],
        "analysis": {"status": "collection-only", "summary": ""},
        "human_readable": {"summary": "A synthetic record.", "markdown": "# Research record"},
        "review": {"status": None},
        "legacy": {},
    }


def _records(*urls: str) -> dict:
    return {url: _record(url) for url in urls}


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
    docs = build_documents(
        db, run_id="ai26-noopunk-qwen-1", records=_records("https://x.example/1")
    )
    assert [d["source_url"] for d in docs] == ["https://x.example/1"]
    doc = docs[0]
    assert doc["project_id"] == "ai26"
    assert doc["run_id"] == "ai26-noopunk-qwen-1"
    # The stored result is the canonical record envelope, with the Qwen narrative attached where
    # every reader looks for it (analysis state + human_readable markdown).
    result = doc["result"]
    assert result["content"]["text"] == "A synthetic source text."
    assert result["evidence"] and result["source"]["platform"] == "rss"
    assert "analysis" not in result["analysis"], "the phase-2 dict must not be nested inside itself"
    assert result["analysis"]["status"] == "analyzed"
    assert result["analysis"]["completed_at"] == "2026-12-12T10:00:00Z"
    assert result["human_readable"]["markdown"] == _sample_analysis()["analysis"]
    assert result["analysis"]["model_runs"][-1]["resolved_model"] == "qwen3.8-flash"
    assert "_id" not in result
    assert doc["provenance"]["machine"] == "noopunk"
    assert doc["provenance"]["model"] == "qwen3.8-flash"
    assert "created_at" in doc


def test_fingerprint_ignores_nothing_and_is_stable():
    a = {"x": [1, 2, 3], "y": "text"}
    b = {"y": "text", "x": [1, 2, 3]}
    assert fingerprint({"output": a}) == fingerprint({"output": b})
    assert fingerprint({"output": a}) != fingerprint({"output": {**a, "y": "other"}})


class _FakeResults:
    """Model the unique index and transactional rollback, not a real Mongo server."""

    def __init__(self):
        self.docs = []
        self.next_id = 1
        self.fail_insert = False
        self.fail_update = False
        self.database = type("Database", (), {"client": self})()

    def start_session(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def with_transaction(self, callback):
        from copy import deepcopy

        before = deepcopy(self.docs)
        try:
            return callback(self)
        except Exception:
            self.docs = before
            raise

    def find_one(self, query, projection=None, session=None):
        for d in self.docs:
            if (
                d.get("project_id") == query.get("project_id")
                and d.get("run_id") == query.get("run_id")
                and d.get("source_url") == query.get("source_url")
                and "superseded_by" not in d
            ):
                return dict(d)
        return None

    def update_one(self, filt, upd, session=None):
        if self.fail_update:
            raise RuntimeError("injected update failure")
        for d in self.docs:
            if d.get("_id") == filt["_id"] and "superseded_by" not in d:
                d["superseded_by"] = upd["$set"]["superseded_by"]
                return type("Result", (), {"matched_count": 1})()
        return type("Result", (), {"matched_count": 0})()

    def insert_one(self, doc, session=None):
        if self.fail_insert:
            raise RuntimeError("injected insert failure")
        fields = ("project_id", "run_id", "idempotency_key")
        if any(all(d[k] == doc[k] for k in fields) for d in self.docs):
            raise RuntimeError("duplicate unique key")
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
    docs = build_documents(db, run_id="r1", records=_records("https://x.example/1"))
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
                json.dumps({"analysis": "narrative A"}),
                "",
                "",
                "2026-12-12T10:00:00Z",
            )
        ],
    )
    fake = _FakeResults()
    first = write_documents(
        fake, build_documents(db, run_id="r1", records=_records("https://x.example/1"))
    )

    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps({"analysis": "narrative B"}),
                "",
                "",
                "2026-12-12T11:00:00Z",
            )
        ],
    )
    second = write_documents(
        fake, build_documents(db, run_id="r1", records=_records("https://x.example/1"))
    )

    assert first["current"] == 1
    assert second == {"current": 1, "superseded": 1, "skipped": 0}
    current = [d for d in fake.docs if "superseded_by" not in d]
    assert len(current) == 1
    assert current[0]["result"]["human_readable"]["markdown"] == "narrative B"


def test_only_explicit_ai26_rows_are_decoded(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (project, "same", "discourse_analysis", "done", output, "", "", "now")
            for project, output in [
                ("ai26", json.dumps(_sample_analysis())),
                ("other", "unreadable"),
                ("", "unreadable"),
                ("AI26", "unreadable"),
            ]
        ],
    )
    docs = build_documents(db, run_id="synthetic", records=_records("same"))
    assert len(docs) == 1
    assert docs[0]["result"]["human_readable"]["markdown"] == _sample_analysis()["analysis"]
    with pytest.raises(ValueError, match="ai26"):
        build_documents(
            db, run_id="synthetic", records=_records("https://x.example/1"), project_id="other"
        )


def test_writer_checks_entire_batch_before_first_write():
    fake = _FakeResults()
    with pytest.raises(ValueError, match="ai26"):
        write_documents(fake, iter([{"project_id": "ai26"}, {"project_id": "other"}]))
    assert fake.docs == []


def test_a_row_without_its_source_record_is_not_published(tmp_path):
    """The regression that mattered: six rows sat in the ledger and stayed invisible.

    Writing only the phase-2 output produced `result = {"analysis": {...}}`, which has no
    `content`, no `evidence` and no `analysis.status`, so every reader treated the document as
    collection-only. A row whose record cannot be found must therefore not be exported at all.
    """
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/known",
                "discourse_analysis",
                "done",
                json.dumps({"analysis": "narrative"}),
                "",
                "",
                "2026-12-12T10:00:00Z",
            ),
            (
                "ai26",
                "https://x.example/orphan",
                "discourse_analysis",
                "done",
                json.dumps({"analysis": "narrative"}),
                "",
                "",
                "2026-12-12T10:00:00Z",
            ),
        ],
    )

    docs = build_documents(db, run_id="r1", records=_records("https://x.example/known"))

    assert [d["source_url"] for d in docs] == ["https://x.example/known"]


def test_a_record_without_content_text_is_not_published(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps({"analysis": "narrative"}),
                "",
                "",
                "2026-12-12T10:00:00Z",
            )
        ],
    )
    record = _record("https://x.example/1", text="")

    assert build_documents(db, run_id="r1", records={"https://x.example/1": record}) == []


@pytest.mark.parametrize("failure", ["fail_insert", "fail_update"])
def test_failed_replacement_preserves_current_generation(failure):
    fake = _FakeResults()
    original = {
        "project_id": "ai26",
        "run_id": "synthetic",
        "source_url": "example",
        "idempotency_key": "original",
        "generation_fingerprint": "old",
    }
    write_documents(fake, [original])
    setattr(fake, failure, True)
    replacement = dict(original, generation_fingerprint="new")
    with pytest.raises(RuntimeError, match="injected"):
        write_documents(fake, [replacement])
    assert len(fake.docs) == 1
    assert "superseded_by" not in fake.docs[0]
    assert fake.docs[0]["generation_fingerprint"] == "old"
    setattr(fake, failure, False)
    assert write_documents(fake, [replacement])["superseded"] == 1
    assert write_documents(fake, [replacement])["skipped"] == 1
    assert fake.docs[0]["superseded_by"] == fake.docs[1]["_id"]
    assert fake.docs[0]["idempotency_key"] != fake.docs[1]["idempotency_key"]


def test_replacement_without_transactions_does_not_mutate():
    fake = _FakeResults()
    original = {
        "project_id": "ai26",
        "run_id": "synthetic",
        "source_url": "example",
        "idempotency_key": "original",
        "generation_fingerprint": "old",
    }
    write_documents(fake, [original])

    def unavailable():
        raise RuntimeError("transactions unavailable")

    fake.start_session = unavailable
    with pytest.raises(RuntimeError, match="transactions unavailable"):
        write_documents(fake, [dict(original, generation_fingerprint="new")])
    assert len(fake.docs) == 1
    assert "superseded_by" not in fake.docs[0]
