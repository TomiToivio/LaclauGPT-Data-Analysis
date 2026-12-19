"""Isolated replica-set proof for the exporter supersession path.

The synthetic suite (`test_export_noopunk_results.py`,
`test_issue946_generation_identity.py`) proves the supersede *logic* against a
fake collection. This module proves the same logic against a **real** single-node
replica set: real sessions, real multi-document transactions, real unique index.

The integration cases run only against a dedicated loopback scratch replica set::

    mongod --replSet rs0 --dbpath /tmp/rs-proof/db --port 27299 --fork \
        --logpath /tmp/rs-proof/mongod.log --bind_ip 127.0.0.1
    mongosh --quiet --port 27299 --eval 'rs.initiate({_id:"rs0",members:[{_id:0,host:"127.0.0.1:27299"}]})'
    EXPORTER_RS_URI="mongodb://127.0.0.1:27299/?replicaSet=rs0" pytest tests/test_exporter_replica_set.py

Never point this at a live database: the test uses its own database name and
drops it. No deployment, no index change on any live collection.
"""

from __future__ import annotations

import importlib.util
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

pymongo = pytest.importorskip("pymongo")
from pymongo.errors import DuplicateKeyError  # noqa: E402

RS_URI = os.environ.get("EXPORTER_RS_URI")
SCRATCH_URI = "mongodb://127.0.0.1:27299/?replicaSet=rs0"
SCRATCH_MEMBER = "127.0.0.1:27299"

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPORTER_PATH = REPO_ROOT / "tools" / "export_noopunk_results.py"


def _load_exporter():
    spec = importlib.util.spec_from_file_location("export_noopunk_results", EXPORTER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


exporter = _load_exporter()

SRC = "https://example.invalid/rs-proof/1"
KEY = "synthetic:rs-proof-src1"


def _doc(fp: str, *, source: str = SRC, key: str = KEY) -> dict:
    return {
        "project_id": exporter.PROJECT_ID,
        "run_id": "rs-proof-run",
        "source_url": source,
        "idempotency_key": key,
        "generation_fingerprint": fp,
        "result": {"content": {"text": f"proof {fp}"}, "analysis": {"status": "done"}},
        "created_at": datetime(2026, 12, 17, tzinfo=UTC),
    }


class _Proxy:
    """Delegating collection wrapper for fault injection."""

    def __init__(self, coll, *, fail_update=False, fail_insert=False, stale_outer=None):
        self._c = coll
        self._fail_update = fail_update
        self._fail_insert = fail_insert
        self._stale_outer = stale_outer
        self._outer_done = False

    def __getattr__(self, item):
        return getattr(self._c, item)

    def find_one(self, *a, **kw):
        if self._stale_outer is not None and not self._outer_done and "session" not in kw:
            self._outer_done = True
            return self._stale_outer
        return self._c.find_one(*a, **kw)

    def insert_one(self, doc, *a, **kw):
        if self._fail_insert:
            raise RuntimeError("injected insert failure")
        return self._c.insert_one(doc, *a, **kw)

    def update_one(self, *a, **kw):
        if self._fail_update:

            class _Result:
                matched_count = 0

            return _Result()
        return self._c.update_one(*a, **kw)


def _require_scratch_uri(uri: str) -> str:
    if uri != SCRATCH_URI:
        raise ValueError("Only the documented dedicated loopback scratch URI is allowed")
    return uri


@pytest.mark.parametrize(
    "uri",
    [
        "mongodb://example.invalid:27299/?replicaSet=rs0",
        "mongodb://127.0.0.1:27017/?replicaSet=rs0",
        "mongodb+srv://example.invalid",
        "mongodb://127.0.0.1:27299/?replicaSet=rs0&authSource=admin",
    ],
)
def test_non_scratch_uri_refused(uri):
    with pytest.raises(ValueError, match="dedicated loopback scratch URI"):
        _require_scratch_uri(uri)


def test_documented_scratch_uri_allowed():
    assert _require_scratch_uri(SCRATCH_URI) == SCRATCH_URI


@pytest.fixture()
def rs_coll():
    if not RS_URI:
        pytest.skip("EXPORTER_RS_URI not set (needs a throwaway replica set)")
    uri = _require_scratch_uri(RS_URI)
    client = pymongo.MongoClient(uri, directConnection=True, serverSelectionTimeoutMS=8000)
    try:
        hello = client.admin.command("hello")
        if (
            hello.get("setName") != "rs0"
            or hello.get("isWritablePrimary") is not True
            or hello.get("hosts") != [SCRATCH_MEMBER]
            or hello.get("passives")
            or hello.get("arbiters")
        ):
            pytest.fail("Expected an isolated writable single-member scratch replica set")
    except BaseException:
        client.close()
        raise
    dbname = f"rs_proof_{uuid.uuid4().hex}"
    coll = client[dbname]["synthetic__analysis_results"]
    try:
        # Mirror the live index contract exactly (task_queue/mongo_store.py).
        coll.create_index(
            [("project_id", 1), ("run_id", 1), ("idempotency_key", 1)],
            unique=True,
            name="analysis_result_idempotency",
        )
        coll.create_index(
            [("project_id", 1), ("run_id", 1), ("source_url", 1)],
            name="analysis_result_source_url",
        )
        coll.create_index(
            [("project_id", 1), ("run_id", 1), ("source_url", 1), ("superseded_by", 1)],
            name="analysis_result_current",
        )
        yield coll
    finally:
        try:
            client.drop_database(dbname)
        finally:
            client.close()


def test_first_insert_keeps_original_key(rs_coll):
    counts = exporter.write_documents(rs_coll, [_doc("fp-A")])
    row = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    assert counts == {"current": 1, "superseded": 0, "skipped": 0}
    assert row["idempotency_key"] == KEY
    assert "superseded_by" not in row


def test_same_fingerprint_replay_is_skipped(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    counts = exporter.write_documents(rs_coll, [_doc("fp-A")])
    assert counts == {"current": 0, "superseded": 0, "skipped": 1}
    assert rs_coll.count_documents({"source_url": SRC}) == 1


def test_transactional_supersede_commits_on_a_real_replica_set(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    counts = exporter.write_documents(rs_coll, [_doc("fp-B")])
    rows = list(rs_coll.find({"source_url": SRC}))
    current = [r for r in rows if "superseded_by" not in r]
    old = [r for r in rows if "superseded_by" in r]
    assert counts == {"current": 1, "superseded": 1, "skipped": 0}
    assert len(rows) == 2
    assert len(current) == 1
    assert current[0]["logical_idempotency_key"] == KEY
    assert current[0]["idempotency_key"].startswith("noopunk-generation:")
    assert old[0]["superseded_by"] == current[0]["generation_id"]


def test_a_b_a_creates_distinct_rows_under_the_real_unique_index(rs_coll):
    doc_a = _doc("fp-A")
    exporter.write_documents(rs_coll, [doc_a])
    exporter.write_documents(rs_coll, [_doc("fp-B")])
    exporter.write_documents(rs_coll, [doc_a])
    rows = list(rs_coll.find({"source_url": SRC}))
    generations = [r["generation_id"] for r in rows]
    assert len(rows) == 3
    assert len(set(generations)) == 3
    assert len({r["idempotency_key"] for r in rows}) == 3
    assert sum("superseded_by" not in r for r in rows) == 1
    assert rs_coll.index_information()["analysis_result_idempotency"]["unique"] is True


def test_unique_index_is_enforced_by_the_server(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    with pytest.raises(DuplicateKeyError):
        rs_coll.insert_one(_doc("fp-A"))


def test_cross_identity_supersede_is_refused_without_writing(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    before = rs_coll.count_documents({"source_url": SRC})
    with pytest.raises(RuntimeError, match="another logical identity"):
        exporter.write_documents(rs_coll, [_doc("fp-X", key="synthetic:rs-proof-other-identity")])
    assert rs_coll.count_documents({"source_url": SRC}) == before


def test_rollback_on_update_failure_leaves_no_orphan_successor(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    current_before = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    with pytest.raises(RuntimeError, match="changed during replacement"):
        exporter.write_documents(_Proxy(rs_coll, fail_update=True), [_doc("fp-C")])
    rows = list(rs_coll.find({"source_url": SRC}))
    current_after = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    assert len(rows) == 1
    assert current_after["_id"] == current_before["_id"]
    assert "superseded_by" not in current_after


def test_rollback_on_insert_failure_leaves_current_row_untouched(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    current_before = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    with pytest.raises(RuntimeError, match="injected insert failure"):
        exporter.write_documents(_Proxy(rs_coll, fail_insert=True), [_doc("fp-C")])
    current_after = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    assert rs_coll.count_documents({"source_url": SRC}) == 1
    assert current_after["_id"] == current_before["_id"]


def test_fencing_refuses_a_stale_outer_read(rs_coll):
    exporter.write_documents(rs_coll, [_doc("fp-A")])
    current = rs_coll.find_one({"source_url": SRC, "superseded_by": {"$exists": False}})
    stale = dict(current)
    stale["generation_fingerprint"] = "fp-STALE"
    with pytest.raises(RuntimeError, match="Current generation changed before replacement"):
        exporter.write_documents(_Proxy(rs_coll, stale_outer=stale), [_doc("fp-D")])
    assert rs_coll.count_documents({"source_url": SRC}) == 1
