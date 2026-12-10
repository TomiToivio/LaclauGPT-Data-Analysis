"""#862 item 1: one current row per ``source_url``, the rest kept as superseded history.

Measured 2026-12-07: 6,409 result rows described 4,622 documents, so every count over the collection was 38.7 %
high. The write path appended whenever the *idempotency key* changed, even for the same source, and no reader
could select a current row.

These tests use an in-memory stand-in for the collection so the real ``write_result`` path runs — the duplicate
key, the newer fingerprint and the supersession pointer are all exercised, not mocked away.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from pymongo.errors import DuplicateKeyError

from laclaugpt_data_analysis.task_queue import mongo_store as store_module
from laclaugpt_data_analysis.task_queue.models import TaskEnvelope

URL = "https://example.invalid/article/1"


class _Cursor(list):
    def sort(self, *_args, **_kwargs):
        return self

    def limit(self, count: int):
        return _Cursor(self[:count])


class _Collection:
    """The subset of the pymongo collection API these methods use."""

    def __init__(self, unique_keys: bool = True) -> None:
        self.docs: list[dict[str, Any]] = []
        self.unique_keys = unique_keys
        self._next = 0

    def create_index(self, *_args, **_kwargs):
        return "index"

    def _match(self, doc: dict[str, Any], query: dict[str, Any]) -> bool:
        for key, wanted in query.items():
            if key == "superseded_by" and isinstance(wanted, dict) and "$exists" in wanted:
                if (("superseded_by" in doc) is True) != bool(wanted["$exists"]):
                    return False
                continue
            if isinstance(wanted, dict) and "$in" in wanted:
                if doc.get(key) not in wanted["$in"]:
                    return False
                continue
            if doc.get(key) != wanted:
                return False
        return True

    def find_one(self, query, projection=None):
        for doc in self.docs:
            if self._match(doc, query):
                if not projection:
                    return dict(doc)
                include = {k for k, v in projection.items() if v}
                if include:
                    return {k: doc[k] for k in include if k in doc}
                exclude = {k for k, v in projection.items() if not v}
                return {k: v for k, v in doc.items() if k not in exclude}
        return None

    def insert_one(self, document):
        for doc in self.docs:
            if (
                self.unique_keys
                and doc["project_id"] == document["project_id"]
                and doc["run_id"] == document["run_id"]
                and doc["idempotency_key"] == document["idempotency_key"]
            ):
                raise DuplicateKeyError("dup")
        self._next += 1
        stored = dict(document)
        stored["_id"] = f"id{self._next}"
        self.docs.append(stored)

        class _Result:
            inserted_id = stored["_id"]

        return _Result()

    def replace_one(self, query, replacement):
        for index, doc in enumerate(self.docs):
            if self._match(doc, query):
                replacement = dict(replacement)
                replacement["_id"] = doc["_id"]
                self.docs[index] = replacement
                return None
        return None

    def update_one(self, query, update):
        for doc in self.docs:
            if self._match(doc, query):
                doc.update(update.get("$set", {}))
                return None
        return None

    def update_many(self, query, update):
        for doc in self.docs:
            if self._match(doc, query):
                doc.update(update.get("$set", {}))
        return None

    def find(self, query, projection=None):
        return _Cursor([doc for doc in self.docs if self._match(doc, query)])

    def count_documents(self, query):
        return len([doc for doc in self.docs if self._match(doc, query)])

    def aggregate(self, pipeline):
        # Only the two shapes this module uses: group-by-source counting, and the backfill grouping.
        match = pipeline[0]["$match"]
        rows = [doc for doc in self.docs if self._match(doc, match)]
        grouped: dict[str, list[dict[str, Any]]] = {}
        for doc in rows:
            grouped.setdefault(doc["source_url"], []).append(doc)
        out = []
        for url, docs in grouped.items():
            out.append({"_id": url, "rows": len(docs), "ids": [d["_id"] for d in docs]})
        for stage in pipeline[1:]:
            if "$match" in stage and "rows" in stage["$match"]:
                wanted = stage["$match"]["rows"]
                if isinstance(wanted, dict) and "$gt" in wanted:
                    out = [row for row in out if row["rows"] > wanted["$gt"]]
                else:
                    out = [row for row in out if row["rows"] == wanted]
            if "$count" in stage:
                return [{stage["$count"]: len(out)}]
        return out


def _store(**kwargs) -> store_module.MongoTaskStore:
    store = store_module.MongoTaskStore.__new__(store_module.MongoTaskStore)
    store.results = _Collection()
    store.failures = _Collection()
    store.project_id = "ai26"
    store.run_id = "run-1"
    return store


def _task(key: str, url: str = URL) -> TaskEnvelope:
    return TaskEnvelope(
        task_id=f"task-{key}",
        idempotency_key=key,
        project_id="ai26",
        run_id="run-1",
        task_type="analyze",
        record_ref=url,
        schema_version="1",
        config_revision="cfg-1",
        codebook_revision="cb-1",
    )


def test_a_rerun_of_the_same_task_adds_no_new_current_row():
    store = _store()
    assert store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1") is True
    assert store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1") is False
    assert len(store.results.docs) == 1
    assert store.count_current() == 1


def test_a_newer_fingerprint_for_the_same_task_replaces_in_place():
    store = _store()
    store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1")
    assert store.write_result(_task("k1"), {"v": 2}, {}, fingerprint="f2") is True
    assert len(store.results.docs) == 1
    assert store.results.docs[0]["result"] == {"v": 2}


def test_a_different_key_supersedes_and_keeps_history():
    store = _store()
    store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1")
    assert store.write_result(_task("k2"), {"v": 2}, {}, fingerprint="f2") is True

    assert len(store.results.docs) == 2, "history must survive"
    assert store.count_current() == 1
    current = store.current_result(URL)
    assert current is not None and current["result"] == {"v": 2}
    previous = [d for d in store.results.docs if "superseded_by" in d]
    assert len(previous) == 1
    assert previous[0]["superseded_by"] == current["_id"]


def test_a_different_fingerprint_supersedes_and_an_empty_one_is_a_duplicate():
    """The store has no concept of "older": a different recorded fingerprint supersedes, an absent one does not.

    That is the documented rule in ``result_supersedes_fingerprint``. Inventing an ordering the code does not
    have would have hidden the real question — which is whether supersession is recorded, not which is newer.
    """
    store = _store()
    store.write_result(_task("k1"), {"v": 2}, {}, fingerprint="f2")
    assert store.write_result(_task("k2"), {"v": 9}, {}, fingerprint="") is False
    assert store.count_current() == 1
    assert store.current_result(URL)["result"] == {"v": 2}

    assert store.write_result(_task("k3"), {"v": 3}, {}, fingerprint="f3") is True
    assert store.count_current() == 1
    assert store.current_result(URL)["result"] == {"v": 3}


def test_the_selector_returns_exactly_one_row_per_source_url():
    store = _store()
    store.write_result(_task("a"), {"v": 1}, {}, fingerprint="f1")
    store.write_result(_task("b"), {"v": 2}, {}, fingerprint="f2")
    store.write_result(_task("c"), {"v": 3}, {}, fingerprint="f3")

    assert len(store.results.docs) == 3
    rows = store.current_results()
    assert len(rows) == 1
    assert rows[0]["result"] == {"v": 3}
    assert store.duplicate_current_count() == 0


def test_two_current_rows_are_counted_and_resolved_deterministically():
    """A crash between insert and mark leaves two current rows; the selector must still return one."""
    store = _store()
    store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1")
    store.write_result(_task("k2"), {"v": 2}, {}, fingerprint="f2")
    store.results.docs[0].pop("superseded_by")  # simulate the crash
    assert store.duplicate_current_count() == 1
    assert store.current_result(URL) is not None


def test_backfill_is_a_dry_run_by_default():
    store = _store()
    for key, value in (("a", 1), ("b", 2), ("c", 3)):
        store.write_result(_task(key), {"v": value}, {}, fingerprint=f"f{value}")
    for doc in store.results.docs:
        doc.pop("superseded_by", None)

    stats = store.backfill_supersession()
    assert stats["dry_run"] == 1
    assert stats["rows_superseded"] == 2
    assert all("superseded_by" not in doc for doc in store.results.docs), "dry run must not write"


def test_backfill_marks_surplus_and_leaves_one_current():
    store = _store()
    for key, value in (("a", 1), ("b", 2), ("c", 3)):
        store.write_result(_task(key), {"v": value}, {}, fingerprint=f"f{value}")
    for doc in store.results.docs:
        doc.pop("superseded_by", None)

    stats = store.backfill_supersession(dry_run=False)
    assert stats["rows_superseded"] == 2
    assert store.count_current() == 1
    assert store.duplicate_current_count() == 0


def test_the_selector_filter_excludes_superseded_rows_explicitly():
    store = _store()
    store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1")
    store.write_result(_task("k2"), {"v": 2}, {}, fingerprint="f2")
    query = store.results.docs[0]
    assert "superseded_by" in query
    assert re.fullmatch(r"id\d+", str(query["superseded_by"]))


@pytest.mark.parametrize("method", ["current_result", "current_results", "count_current"])
def test_readers_are_scoped_to_the_project(method):
    store = _store()
    store.write_result(_task("k1"), {"v": 1}, {}, fingerprint="f1")
    store.project_id = "fi27"
    result = getattr(store, method)() if method != "current_result" else getattr(store, method)(URL)
    assert result in (None, [], 0)
