"""Dispatch is a behaviour, not a library of parts (#602).

Before this, `AgentRegistry.select` and `fallback()` had no callers: the availability policy, the durable
queue and the fallback contract all existed and none of them were wired together. These tests pin the
behaviour that wiring has to have, with fakes, offline.

The most important case is the first one. The optional pool must be switchable off without the baseline
pipeline noticing, so the disabled path is asserted by making every collaborator explode on contact.
"""

from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta
from typing import Any

from laclaugpt_data_analysis.agent_contract import Decision, Operation, Request, Worker
from laclaugpt_data_analysis.agent_dispatch import Dispatch, dispatch
from laclaugpt_data_analysis.agent_task_store import TaskStore

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def request(**kw: Any) -> Request:
    return Request(
        **{
            "task_id": "t1",
            "correlation_id": "c1",
            "caller": "research",
            "operation": "collection.discover",
            "payload_ref": "p1",
            "idempotency_key": "k1",
            "permission_scope": "private",
            "deadline": NOW + timedelta(hours=2),
            "config_revision": "1",
            "prompt_revision": "1",
            "model_revision": "1",
            **kw,
        }
    )


def worker(**kw: Any) -> Worker:
    return Worker(
        **{
            "instance_id": "a",
            "boot_id": "b",
            "heartbeat": NOW,
            "state": "idle",
            "operations": ["collection.discover", "rag.retrieve", "analysis.summarize"],
            "scopes": ["private"],
            "capabilities": [],
            "skill_revision": "1",
            "model_revision": "1",
            **kw,
        }
    )


class Explodes:
    """A collaborator that fails the test the moment the disabled path touches it."""

    def __getattr__(self, name: str):
        raise AssertionError(f"the disabled path must not use {name}")

    def __call__(self, *args: Any, **kwargs: Any):
        raise AssertionError("the disabled path must not publish")


class FakeRegistry:
    def __init__(self, store, status="dispatched"):
        self.store = store
        self.status = status
        self.calls = []

    def select(self, req, now):
        return Decision(
            status="available" if self.status == "dispatched" else "offline",
            worker_id="a" if self.status == "dispatched" else None,
        )

    def dispatch(self, req, now):
        from laclaugpt_data_analysis.agent_registry import Dispatch as Reservation

        assert self.store.document is not None
        self.calls.append(req.task_id)
        if self.status == "error":
            raise OSError("offline")
        return Reservation(self.status, "a" if self.status == "dispatched" else None)


class FakeStore:
    def __init__(self):
        self.document = None

    def submit(self, req, now, *, retry_enabled=False):
        if self.document is None:
            self.document = {
                **req.model_dump(),
                "state": "queued",
                "next_attempt_at": now,
                "retry_enabled": retry_enabled,
            }
        return self.document

    def defer(self, task_id, now):
        assert task_id == self.document["task_id"]
        self.document["next_attempt_at"] = now + timedelta(hours=1)
        return True

    def due(self, now, *, limit):
        return [self.document] if self.document["next_attempt_at"] <= now else []


class DispatchTests(unittest.TestCase):
    def test_disabled(self):
        self.assertEqual(
            dispatch(request(), registry=None, store=Explodes(), now=NOW),
            Dispatch("disabled", "optional agents are not configured"),
        )

    def test_durable_identity_and_atomic_dispatch(self):
        store = FakeStore()
        registry = FakeRegistry(store)
        self.assertTrue(dispatch(request(), registry=registry, store=store, now=NOW).dispatched)
        outcome = dispatch(request(task_id="different"), registry=registry, store=store, now=NOW)
        self.assertEqual(outcome.task_id, "t1")
        self.assertEqual(registry.calls, ["t1", "t1"])

    def test_offline_scheduled_work_retries_original_task(self):
        from laclaugpt_data_analysis.agent_dispatch import retry_due

        store = FakeStore()
        registry = FakeRegistry(store, "offline")
        outcome = dispatch(request(), registry=registry, store=store, now=NOW)
        self.assertEqual(outcome.status, "deferred")
        self.assertTrue(store.document["retry_enabled"])
        self.assertEqual(store.document["next_attempt_at"], NOW + timedelta(hours=1))
        registry.status = "dispatched"
        self.assertEqual(retry_due(registry=registry, store=store, now=NOW), [])
        result = retry_due(registry=registry, store=store, now=NOW + timedelta(hours=1))
        self.assertTrue(result[0].dispatched)
        self.assertEqual(result[0].task_id, "t1")

    def test_redis_outage_keeps_schedule(self):
        store = FakeStore()
        outcome = dispatch(request(), registry=FakeRegistry(store, "error"), store=store, now=NOW)
        self.assertEqual(outcome.status, "deferred")
        self.assertEqual(outcome.reason, "transport unavailable")

    def test_interactive_fallback_no_storage(self):
        for operation, status in [(Operation.RETRIEVE, "local"), (Operation.ANSWER, "unavailable")]:
            outcome = dispatch(
                request(operation=operation),
                registry=FakeRegistry(None, "offline"),
                store=Explodes(),
                now=NOW,
            )
            self.assertEqual(outcome.status, status)

    def test_expired_request_is_not_deferred(self):
        outcome = dispatch(request(deadline=NOW), registry=Explodes(), store=Explodes(), now=NOW)
        self.assertEqual(outcome.status, "unavailable")


class _CountedCollection:
    """Just enough collection to exercise lease counting without Mongo."""

    def __init__(self, running: int) -> None:
        self.running = running
        self.claimed = 0

    def count_documents(self, query: dict) -> int:
        assert query["state"] == "running"
        assert query["lease_until"] == {"$gt": NOW} or query["lease_until"]["$gt"] == NOW
        return self.running

    def find_one_and_update(self, query: dict, update: dict, return_document: bool = True) -> dict:
        self.claimed += 1
        return {"task_id": "t1"}


class CapacityTests(unittest.TestCase):
    """Capacity is enforced where the lease is taken, not where it is advertised."""

    def test_a_full_worker_cannot_claim_more_work(self) -> None:
        collection = _CountedCollection(running=1)
        store = TaskStore(collection)

        claim = store.claim(request(), worker(capacity=1), NOW)

        self.assertIsNone(claim)
        self.assertEqual(collection.claimed, 0, "no task may be leased when the worker is full")

    def test_a_worker_with_room_still_claims(self) -> None:
        collection = _CountedCollection(running=0)
        store = TaskStore(collection)

        self.assertIsNotNone(store.claim(request(), worker(capacity=1), NOW))
        self.assertEqual(collection.claimed, 1)

    def test_room_is_measured_by_live_leases_not_by_the_heartbeat(self) -> None:
        """A stale `in_flight: 0` in a heartbeat must not license extra work."""
        collection = _CountedCollection(running=2)
        store = TaskStore(collection)

        claim = store.claim(request(), worker(capacity=2, in_flight=0), NOW)

        self.assertIsNone(claim)
        self.assertEqual(collection.claimed, 0)


if __name__ == "__main__":
    unittest.main()
