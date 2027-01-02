"""Synthetic tests for atomic dispatch routing, plus opt-in real Redis checks."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from laclaugpt_data_analysis.agent_contract import PREFIX, Request, Worker
from laclaugpt_data_analysis.agent_registry import AgentRegistry


def request(now, task_id):
    return Request(
        task_id=task_id,
        correlation_id=task_id,
        caller="research",
        operation="analysis.summarize",
        payload_ref="synthetic-ref",
        idempotency_key=task_id,
        permission_scope="private",
        deadline=now + timedelta(minutes=5),
        config_revision="1",
        prompt_revision="1",
        model_revision="1",
    )


def worker(now, worker_id):
    return Worker(
        instance_id=worker_id,
        boot_id="boot",
        heartbeat=now,
        state="idle",
        operations=["analysis.summarize"],
        scopes=["private"],
        skill_revision="1",
        model_revision="1",
    )


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.calls = []

    def set(self, key, value, **kwargs):
        self.data[key] = value

    def get(self, key):
        return self.data.get(key)

    def scan_iter(self, **kwargs):
        return [key for key in self.data if ":workers:" in key]

    def eval(self, *args):
        self.calls.append(args)
        return 1


class DispatchTests(unittest.TestCase):
    def test_no_worker_and_reference_only(self):
        now = datetime.now(UTC)
        client = FakeRedis()
        registry = AgentRegistry(client)
        task = request(now, "t1")
        self.assertEqual(registry.dispatch(task, now).status, "offline")
        registry.heartbeat(worker(now, "w1"))
        result = registry.dispatch(task, now)
        self.assertEqual(result.status, "dispatched")
        self.assertEqual(result.worker_id, "w1")
        self.assertIn("t1", client.calls[0])
        self.assertNotIn(task.payload_ref, client.calls[0])
        self.assertTrue(registry.release("t1", result))


@unittest.skipUnless(os.environ.get("AI26_TEST_REDIS_URL"), "requires disposable Redis")
class RedisDispatchTests(unittest.TestCase):
    def test_concurrent_dispatch_never_overbooks_and_release_is_fenced(self):
        import redis

        client = redis.Redis.from_url(os.environ["AI26_TEST_REDIS_URL"])
        # Use a dedicated disposable Redis DB; unrelated workers invalidate this test.
        self.assertFalse(list(client.scan_iter(match=f"{PREFIX}:*")))
        registry = AgentRegistry(client)
        now = datetime.now(UTC)
        task_ids = [uuid4().hex for _ in range(8)]
        registry.heartbeat(worker(now, "test-worker"))
        try:
            with ThreadPoolExecutor(max_workers=8) as executor:
                results = list(
                    executor.map(
                        lambda task_id: registry.dispatch(request(now, task_id), now), task_ids
                    )
                )
            winners = [
                (tid, result)
                for tid, result in zip(task_ids, results, strict=True)
                if result.status == "dispatched"
            ]
            self.assertEqual(len(winners), 1)
            tid, result = winners[0]
            self.assertEqual(registry.dispatch(request(now, tid), now).status, "already_dispatched")
            self.assertEqual(client.xlen(f"{PREFIX}:test-worker:requests"), 1)
            self.assertTrue(registry.renew(tid, result, request(now, tid).deadline))
            self.assertTrue(registry.release(tid, result))
            self.assertFalse(registry.release(tid, result))
            self.assertEqual(registry.dispatch(request(now, tid), now).status, "dispatched")
            self.assertFalse(registry.release(tid, result))
        finally:
            client.delete(
                f"{PREFIX}:workers:test-worker",
                f"{PREFIX}:slots:test-worker:boot",
                f"{PREFIX}:test-worker:requests",
                *(registry._task_key(tid) for tid in task_ids),
            )
