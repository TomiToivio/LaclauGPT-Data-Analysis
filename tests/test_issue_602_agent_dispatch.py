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
    def __init__(self, status: Any = "available", worker_id: str | None = "a") -> None:
        self.status = status
        self.worker_id = worker_id
        self.calls = 0

    def select(self, req: Request, now: datetime) -> Decision:
        self.calls += 1
        return Decision(
            status=self.status, worker_id=self.worker_id if self.status == "available" else None
        )


class FakeStore:
    def __init__(self) -> None:
        self.submitted: list[Request] = []

    def submit(self, req: Request, now: datetime) -> None:
        self.submitted.append(req)


class Recorder:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []

    def __call__(self, worker_id: str, req: Request) -> None:
        self.published.append((worker_id, req.task_id))


class DisabledPoolTests(unittest.TestCase):
    def test_without_a_registry_nothing_is_selected_stored_or_published(self) -> None:
        outcome = dispatch(
            request(),
            registry=None,
            store=Explodes(),
            publish=Explodes(),
            now=NOW,
        )

        self.assertEqual(
            outcome, Dispatch(status="disabled", reason="optional agents are not configured")
        )
        self.assertFalse(outcome.dispatched)


class DispatchTests(unittest.TestCase):
    def test_a_live_worker_is_reserved_and_notified_after_the_task_is_durable(self) -> None:
        store, publish, registry = FakeStore(), Recorder(), FakeRegistry()

        outcome = dispatch(request(), registry=registry, store=store, publish=publish, now=NOW)

        self.assertEqual(outcome.status, "dispatched")
        self.assertEqual(outcome.worker_id, "a")
        self.assertEqual(
            len(store.submitted), 1, "the task must be durable before the notification"
        )
        self.assertEqual(
            publish.published, [("a", "t1")], "the notification carries identifiers only"
        )

    def test_no_notification_is_sent_when_there_is_no_worker(self) -> None:
        store, publish = FakeStore(), Recorder()

        dispatch(request(), registry=FakeRegistry("offline"), store=store, publish=publish, now=NOW)

        self.assertEqual(store.submitted, [])
        self.assertEqual(publish.published, [])


class FallbackTests(unittest.TestCase):
    """A missing worker is not an error: each operation has a documented alternative."""

    def _status(self, operation: Operation, status: str = "offline", **kw: Any) -> str:
        return dispatch(
            request(operation=operation),
            registry=FakeRegistry(status),
            store=Explodes(),
            publish=Explodes(),
            now=NOW,
            **kw,
        ).status

    def test_retrieval_falls_back_to_the_existing_rag_path(self) -> None:
        self.assertEqual(self._status(Operation.RETRIEVE), "local")

    def test_discovery_is_deferred_rather_than_dropped(self) -> None:
        self.assertEqual(self._status(Operation.DISCOVER), "deferred")

    def test_a_busy_pool_defers_scheduled_work(self) -> None:
        self.assertEqual(
            self._status(Operation.SUMMARIZE, status="busy", scheduled=True), "deferred"
        )

    def test_an_interactive_answer_reports_itself_unavailable(self) -> None:
        self.assertEqual(self._status(Operation.ANSWER), "unavailable")

    def test_expiry_is_reported_as_the_reason_not_as_success(self) -> None:
        outcome = dispatch(
            request(),
            registry=FakeRegistry("expired"),
            store=Explodes(),
            publish=Explodes(),
            now=NOW,
        )
        self.assertEqual(outcome.status, "deferred")
        self.assertIn("expired", outcome.reason)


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
