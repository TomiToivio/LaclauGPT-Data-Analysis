"""Generation identity and atomic supersession for the NooPunk exporter (#359 decision 1).

The defect this module pins: ``write_documents`` marked the current row
``superseded_by`` *before* inserting the replacement. When the insert failed —
most naturally because a unique index still holds the same idempotency key —
the source ended up with **no current row at all**, which reads as data loss to
every dashboard that selects on ``superseded_by: {$exists: False}``.

The fix under test: every written document carries a deterministic
``generation_id``; a supersede is atomic with the insert inside one transaction;
when the collection's client cannot run transactions and a supersede is needed,
the writer fails closed **before** writing anything.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3

import pytest
from tools.export_noopunk_results import build_documents, write_documents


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


def _narrative(db, text, *, stamp="2026-12-12T10:00:00Z"):
    _phase2(
        db,
        [
            (
                "ai26",
                "https://x.example/1",
                "discourse_analysis",
                "done",
                json.dumps({"analysis": text}),
                "",
                "",
                stamp,
            )
        ],
    )


def _record(url="https://x.example/1"):
    return {
        "_id": "synthetic-object-id",
        "schema_version": "1.1.0",
        "source_url": url,
        "content": {"text": "A synthetic source text.", "title": "Synthetic", "language": "fi"},
        "source": {"platform": "rss", "author": "Synthetic"},
        "evidence": [
            {"evidence_id": "nodal_point:1:evidence:1", "kind": "llm_proposed_source_evidence"}
        ],
        "analysis": {"status": "collection-only", "summary": ""},
        "human_readable": {"summary": "A synthetic record.", "markdown": "# Research record"},
        "review": {"status": None},
        "legacy": {},
    }


class _DuplicateKey(RuntimeError):
    """Stands in for pymongo.errors.DuplicateKeyError without the dependency."""


class _Transaction:
    def __init__(self, collection):
        self.collection = collection
        self.snapshot = None

    def __enter__(self):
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
    def __init__(self, collection):
        self.collection = collection

    def start_session(self):
        return _Session(self.collection)


class _Database:
    def __init__(self, collection, *, transactions):
        self.collection = collection
        self.client = _Client(collection) if transactions else None


class _Results:
    """pymongo-shaped fake with a real unique index and optional transactions."""

    def __init__(
        self, *, unique_key=("project_id", "run_id", "idempotency_key"), transactions=False
    ):
        self.docs = []
        self.next_id = 1
        self.fail_update = False
        self.fail_insert = False
        self.unique_key = unique_key
        self.database = _Database(self, transactions=transactions)

    def _index(self, doc):
        return tuple(doc.get(k) for k in self.unique_key)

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
        if self.fail_update:
            return type("Result", (), {"matched_count": 0})()
        for d in self.docs:
            if d.get("_id") == filt["_id"] and "superseded_by" not in d:
                d.update(upd["$set"])
                return type("Result", (), {"matched_count": 1})()
        return type("Result", (), {"matched_count": 0})()

    def insert_one(self, doc, **kwargs):
        if self.fail_insert:
            raise RuntimeError("injected insert failure")
        key = self._index(doc)
        if any(self._index(d) == key for d in self.docs):
            raise _DuplicateKey(f"unique index {self.unique_key} rejects {key}")
        doc = dict(doc)
        doc["_id"] = self.next_id
        self.next_id += 1
        self.docs.append(doc)
        return type("Result", (), {"inserted_id": doc["_id"]})()

    # convenience
    def current(self):
        return [d for d in self.docs if "superseded_by" not in d]


def _docs(db, run_id="r1"):
    return build_documents(db, run_id=run_id, records={"https://x.example/1": _record()})


def test_reproduction_a_failed_insert_used_to_strand_the_source(tmp_path):
    """RED before the fix: the old row was already superseded when the insert failed.

    The unique index still keys on the idempotency key, as on the live collection.
    A changed narrative therefore cannot be inserted under that key. The writer
    must not leave the source with no current row — it must either roll the
    supersede back (transaction) or refuse before writing (fail closed).
    """
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(unique_key=("project_id", "run_id", "idempotency_key"), transactions=False)

    _narrative(db, "narrative A")
    write_documents(fake, _docs(db))

    _narrative(db, "narrative B", stamp="2026-12-12T11:00:00Z")
    with pytest.raises(RuntimeError):
        write_documents(fake, _docs(db))

    # The invariant that matters: never lose the current row.
    current = fake.current()
    assert len(current) == 1, "the source lost its current row"
    assert current[0]["result"]["human_readable"]["markdown"] == "narrative A"


def test_a_supersede_without_transaction_support_fails_closed_before_writing(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(unique_key=("project_id", "run_id", "generation_id"), transactions=False)

    _narrative(db, "narrative A")
    write_documents(fake, _docs(db))
    before = copy.deepcopy(fake.docs)

    _narrative(db, "narrative B", stamp="2026-12-12T11:00:00Z")
    with pytest.raises(RuntimeError, match="transaction"):
        write_documents(fake, _docs(db))

    assert fake.docs == before, "a fail-closed supersede must not write anything"


def test_with_transactions_the_supersede_is_atomic(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(transactions=True)

    _narrative(db, "narrative A")
    assert write_documents(fake, _docs(db)) == {"current": 1, "superseded": 0, "skipped": 0}

    _narrative(db, "narrative B", stamp="2026-12-12T11:00:00Z")
    assert write_documents(fake, _docs(db)) == {"current": 1, "superseded": 1, "skipped": 0}

    assert len(fake.docs) == 2
    current = fake.current()
    assert len(current) == 1
    assert current[0]["result"]["human_readable"]["markdown"] == "narrative B"
    superseded = [d for d in fake.docs if "superseded_by" in d][0]
    assert superseded["superseded_by"] == current[0]["generation_id"]


def test_same_fingerprint_is_still_skipped(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(unique_key=("project_id", "run_id", "generation_id"), transactions=False)
    _narrative(db, "narrative A")

    first = write_documents(fake, _docs(db))
    second = write_documents(fake, _docs(db))

    assert first == {"current": 1, "superseded": 0, "skipped": 0}
    assert second == {"current": 0, "superseded": 0, "skipped": 1}
    assert len(fake.docs) == 1


def test_generation_id_is_deterministic_and_distinct(tmp_path):
    from tools.export_noopunk_results import generation_id

    db = tmp_path / "phase_2.sqlite3"

    _narrative(db, "narrative A")
    doc_a = _docs(db)[0]
    _narrative(db, "narrative B", stamp="2026-12-12T11:00:00Z")
    doc_b = _docs(db)[0]

    gid_a = generation_id(doc_a)
    assert gid_a == generation_id(dict(doc_a))  # deterministic
    assert gid_a != generation_id(doc_b)  # a new generation, a new key
    assert (
        gid_a
        == hashlib.sha256(
            "|".join(
                [
                    doc_a["project_id"],
                    doc_a["run_id"],
                    doc_a["idempotency_key"],
                    doc_a["generation_fingerprint"],
                ]
            ).encode("utf-8")
        ).hexdigest()
    )


def test_repeat_generation_uses_existing_unique_index(tmp_path):
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(transactions=True)
    _narrative(db, "narrative A")
    original = _docs(db)
    write_documents(fake, original)
    _narrative(db, "narrative B")
    changed = _docs(db)
    write_documents(fake, changed)
    assert write_documents(fake, changed)["skipped"] == 1
    write_documents(fake, original)
    assert write_documents(fake, original)["skipped"] == 1
    assert len(fake.docs) == 3
    assert len({d["idempotency_key"] for d in fake.docs}) == 3
    assert len({d["generation_id"] for d in fake.docs}) == 3
    assert fake.docs[0]["idempotency_key"] == original[0]["idempotency_key"]
    for row in fake.docs[1:]:
        assert row["logical_idempotency_key"] == original[0]["idempotency_key"]
    assert fake.current()[0]["result"]["human_readable"]["markdown"] == "narrative A"
    assert fake.docs[0]["superseded_by"] == fake.docs[1]["generation_id"]
    assert fake.docs[1]["superseded_by"] == fake.docs[2]["generation_id"]


@pytest.mark.parametrize("failure", ["fail_insert", "fail_update"])
def test_failed_replacement_preserves_prior_current(tmp_path, failure):
    db = tmp_path / "phase_2.sqlite3"
    fake = _Results(transactions=True)
    _narrative(db, "narrative A")
    write_documents(fake, _docs(db))
    before = copy.deepcopy(fake.docs)
    _narrative(db, "narrative B")
    setattr(fake, failure, True)
    with pytest.raises(RuntimeError):
        write_documents(fake, _docs(db))
    assert fake.docs == before
    setattr(fake, failure, False)
    assert write_documents(fake, _docs(db))["superseded"] == 1
    assert len(fake.current()) == 1
