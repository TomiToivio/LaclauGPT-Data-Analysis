"""Offline synthetic compatibility and fallback tests."""

import unittest
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError

from laclaugpt_data_analysis.agent_contract import (
    Operation,
    Request,
    Worker,
    choose_worker,
    fallback,
)

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def request(**kw):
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
            "required_capabilities": ["firefox-local"],
            **kw,
        }
    )


def worker(**kw):
    return Worker(
        **{
            "instance_id": "a",
            "boot_id": "b",
            "heartbeat": NOW,
            "state": "idle",
            "operations": ["collection.discover"],
            "scopes": ["private"],
            "capabilities": ["firefox-local"],
            "skill_revision": "1",
            "model_revision": "1",
            **kw,
        }
    )


class ContractTests(unittest.TestCase):
    def test_route(self):
        self.assertEqual(
            choose_worker(
                request(),
                [
                    worker(instance_id="server", capabilities=[]),
                    worker(instance_id="stale", heartbeat=NOW - timedelta(seconds=61)),
                    worker(instance_id="laptop"),
                ],
                NOW,
            ).worker_id,
            "laptop",
        )

    def test_server_claims_before_laptop(self):
        decision = choose_worker(
            request(),
            [
                worker(instance_id="laptop", claim_priority=0),
                worker(instance_id="server", claim_priority=100),
            ],
            NOW,
        )
        self.assertEqual(decision.worker_id, "server")

    def test_laptop_is_last_resort_when_servers_are_full(self):
        decision = choose_worker(
            request(),
            [
                worker(instance_id="server", claim_priority=100, in_flight=1),
                worker(instance_id="laptop", claim_priority=0),
            ],
            NOW,
        )
        self.assertEqual(decision.worker_id, "laptop")

    def test_offline_laptop_never_claims(self):
        decision = choose_worker(
            request(),
            [
                worker(
                    instance_id="laptop", claim_priority=0, heartbeat=NOW - timedelta(seconds=61)
                ),
            ],
            NOW,
        )
        self.assertEqual(decision.status, "offline")

    def test_busy_and_offline(self):
        self.assertEqual(choose_worker(request(), [], NOW).status, "offline")
        self.assertEqual(choose_worker(request(), [worker(in_flight=1)], NOW).status, "busy")
        self.assertEqual(
            choose_worker(request(), [worker(scopes=["other"])], NOW).status, "offline"
        )

    def test_reference_only(self):
        for bad in (
            {"project_id": "ep24"},
            {"payload_ref": "private raw text"},
            {"raw_text": "private"},
            {"depth": 2},
        ):
            with self.assertRaises(ValidationError):
                request(**bad)

    def test_deadlines_and_fallbacks(self):
        self.assertEqual(choose_worker(request(deadline=NOW), [worker()], NOW).status, "expired")
        self.assertEqual(fallback(Operation.RETRIEVE), "direct_rag")
        self.assertEqual(fallback(Operation.SUMMARIZE, scheduled=True), "defer_one_hour")
        self.assertEqual(fallback(Operation.ANSWER), "unavailable")


if __name__ == "__main__":
    unittest.main()
