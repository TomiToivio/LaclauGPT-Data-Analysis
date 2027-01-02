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


class _Transaction:
    def __init__(self, collection):
        self.collection = collection

    def __enter__(self):
        import copy

        self.snapshot = copy.deepcopy(self.collection.docs)
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.collection.docs = self.snapshot
        return False


class _Session:
    def __init__(self, collection):
        self.collection = collection

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def start_transaction(self):
        return _Transaction(self.collection)


class _Client:
    """Models a replica-set client: supersedes are transactional (module #359)."""

    def __init__(self, collection):
        self.collection = collection

    def start_session(self):
        return _Session(self.collection)


class _FakeResults:
    def __init__(self):
        self.docs = []
        self.next_id = 1
        self.database = type("Database", (), {"client": _Client(self)})()

    def find_one(self, query, projection=None, **kwargs):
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
                    "logical_idempotency_key": d.get("logical_idempotency_key"),
                    "generation_fingerprint": d.get("generation_fingerprint"),
                    "generation_id": d.get("generation_id"),
                }
        return None

    def update_one(self, filt, upd, **kwargs):
        for d in self.docs:
            if d.get("_id") == filt["_id"] and "superseded_by" not in d:
                d["superseded_by"] = upd["$set"]["superseded_by"]
                return type("Result", (), {"matched_count": 1})()
        return type("Result", (), {"matched_count": 0})()

    def insert_one(self, doc, **kwargs):
        doc = dict(doc)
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


def test_machine_override_labels_provenance_and_idempotency(tmp_path):
    """A non-NooPunk host (e.g. the Laskin Qwen run) must not be filed as noopunk."""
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
    docs = build_documents(
        db,
        run_id="ai26-laskin-qwen-1",
        records=_records("https://x.example/1"),
        machine="laskin",
    )
    doc = docs[0]
    assert doc["provenance"]["machine"] == "laskin"
    assert doc["idempotency_key"] == "laskin-qwen:https://x.example/1"


def test_embedded_provenance_follows_execution_and_provider(tmp_path):
    """#610: the envelope must not hard-code qwen-cloud/dashscope for another batch's rows."""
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
    docs = build_documents(
        db,
        run_id="ai26-qwen-1",
        records=_records("https://x.example/1"),
        model="qwen3.8-flash",
        execution="qwen-cloud",
        provider="dashscope",
    )
    run = docs[0]["result"]["analysis"]["model_runs"][-1]
    assert run["requested_mode"] == "qwen-cloud" and run["actual_mode"] == "qwen-cloud"
    assert run["provider"] == "dashscope"
    assert docs[0]["result"]["human_readable"]["generator"] == "qwen-cloud:qwen3.8-flash"

    docs = build_documents(
        db,
        run_id="ai26-local-1",
        records=_records("https://x.example/1"),
        model="gemma4:12b",
        execution="local-ollama",
        provider="ollama",
    )
    run = docs[0]["result"]["analysis"]["model_runs"][-1]
    assert run["requested_mode"] == "local-ollama" and run["actual_mode"] == "local-ollama"
    assert run["provider"] == "ollama"
    assert docs[0]["result"]["human_readable"]["generator"] == "local-ollama:gemma4:12b"

def test_idempotency_key_tag_follows_provider(tmp_path):
    """#1060: an Ollama Cloud run must not be filed under the Qwen key suffix."""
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
    docs = build_documents(
        db,
        run_id="ai26-laptop-ollamacloud-1",
        records=_records("https://x.example/1"),
        model="gemma4:31b-cloud",
        execution="ollama-cloud",
        provider="ollama-cloud",
        machine="laptop-wsl",
    )
    assert docs[0]["idempotency_key"] == "laptop-wsl-ollamacloud:https://x.example/1"
    # The Qwen export keeps its historical key shape.
    qwen = build_documents(
        db,
        run_id="ai26-noopunk-qwen-1",
        records=_records("https://x.example/1"),
        model="qwen3.8-flash",
        execution="qwen-cloud",
        provider="dashscope",
        machine="noopunk",
    )
    assert qwen[0]["idempotency_key"] == "noopunk-qwen:https://x.example/1"
