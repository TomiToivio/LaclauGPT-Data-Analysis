"""Synthetic current-revision compare-and-set tests for the author-day builder."""

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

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
        builder.persist_revision(
            collection, {**original, "version": 2, "payload_hash": "b"}, original
        )
        with self.assertRaisesRegex(RuntimeError, "revision changed"):
            builder.persist_revision(
                collection, {**original, "version": 2, "payload_hash": "c"}, original
            )
        self.assertEqual(collection.current["payload_hash"], "b")

    def test_observation_fence_advances_without_semantic_revision(self):
        original = {"id": "synthetic", "version": 1, "payload_hash": "a"}
        collection = Collection(original.copy())
        builder.persist_revision(
            collection, {"id": "synthetic", "snapshot_started_at": "new"}, original
        )
        self.assertEqual(collection.current["version"], 1)
        with self.assertRaisesRegex(RuntimeError, "revision changed"):
            builder.persist_revision(collection, {**original, "version": 2}, original)

    def test_duplicate_first_insert_is_not_an_upsert(self):
        payload = {"id": "synthetic", "version": 1}
        collection = Collection()
        builder.persist_revision(collection, payload, None)
        with self.assertRaisesRegex(RuntimeError, "duplicate"):
            builder.persist_revision(collection, payload, None)


def test_cli_persists_version_and_rebuilds(monkeypatch, capsys):
    import json

    class Raw:
        rows = [
            {
                "project_id": "ai26",
                "source_url": "https://example.invalid/1",
                "source": {"platform": "x", "author": "acct", "created_at": "2026-11-30T10:00:00Z"},
                "content": {"text": "AI discourse"},
            }
        ]

        def find(self, *args):
            return self.rows

    class Derived(Collection):
        def create_index(self, *args, **kwargs):
            pass

        def find_one(self, *args):
            return self.current.copy() if self.current else None

    raw, derived = Raw(), Derived()
    monkeypatch.setattr(
        builder,
        "_client",
        lambda: ({"db": {"ai26__records": raw, "ai26__author_day": derived}}, "db"),
    )
    args = ["--apply", "--json"]
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["to_insert"] == 1
    assert derived.current["version"] == 1
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["unchanged"] == 1
    raw.rows[0]["content"]["text"] = "Updated AI discourse"
    assert builder.main(args) == 0
    assert json.loads(capsys.readouterr().out)["to_update"] == 1
    assert derived.current["version"] == 2
    assert derived.current["text"].endswith("Updated AI discourse")
