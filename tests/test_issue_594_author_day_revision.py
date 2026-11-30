"""Synthetic current-revision compare-and-set tests for the author-day builder."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location(
    "author_day_builder", Path(__file__).resolve().parents[1] / "scripts/build_ai26_author_days.py"
)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Collection:
    def __init__(self, current=None):
        self.current = current

    def insert_one(self, payload):
        if self.current is not None:
            raise RuntimeError("duplicate id")
        self.current = payload.copy()

    def update_one(self, query, update):
        if not all(self.current.get(k) == v for k, v in query.items()):
            return SimpleNamespace(matched_count=0)
        self.current.update(update["$set"])
        return SimpleNamespace(matched_count=1)


class RevisionTests(unittest.TestCase):
    def test_competing_revision_cannot_overwrite_current(self):
        original = {"id": "synthetic", "version": 1, "payload_hash": "a"}
        collection = Collection(original.copy())
        builder.persist_revision(collection, {**original, "version": 2, "payload_hash": "b"}, original)
        with self.assertRaisesRegex(RuntimeError, "revision changed"):
            builder.persist_revision(collection, {**original, "version": 2, "payload_hash": "c"}, original)
        self.assertEqual(collection.current["payload_hash"], "b")

    def test_observation_fence_advances_without_semantic_revision(self):
        original = {"id": "synthetic", "version": 1, "payload_hash": "a"}
        collection = Collection(original.copy())
        builder.persist_revision(collection, {"id": "synthetic", "snapshot_started_at": "new"}, original)
        self.assertEqual(collection.current["version"], 1)
        with self.assertRaisesRegex(RuntimeError, "revision changed"):
            builder.persist_revision(collection, {**original, "version": 2}, original)

    def test_duplicate_first_insert_is_not_an_upsert(self):
        payload = {"id": "synthetic", "version": 1}
        collection = Collection()
        builder.persist_revision(collection, payload, None)
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            builder.persist_revision(collection, payload, None)
