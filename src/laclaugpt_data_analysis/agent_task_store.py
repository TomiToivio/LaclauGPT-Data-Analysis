"""Durable AI26 task state with atomic Mongo leases and fenced completion.

Clients are injected; no network or optional dependency at import. Deployment
must use an AI26-only authenticated collection identity. Queue messages are
notifications, not authority: workers must win a durable claim before work.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from .agent_contract import Request, Worker, choose_worker

LEASE = timedelta(minutes=2)
MAX_ATTEMPTS = 5


class TaskStore:
    """MongoDB-backed task queue store with deduplication, claims, and lifecycle transitions."""

    def __init__(self, collection):
        self.collection = collection

    def ensure_indexes(self):
        """Create unique indexes for task_id and the project/permission/idempotency composite key."""
        self.collection.create_index("task_id", unique=True)
        self.collection.create_index(
            [("project_id", 1), ("permission_scope", 1), ("idempotency_key", 1)],
            unique=True,
        )
        self.collection.create_index([("state", 1), ("next_attempt_at", 1)])

    def submit(self, request: Request, now: datetime, *, retry_enabled: bool = False):
        # Store datetime as BSON dates, not JSON strings.
        payload = request.model_dump(mode="json")
        payload["deadline"] = request.deadline
        key = {k: payload[k] for k in ("project_id", "permission_scope", "idempotency_key")}
        self.collection.update_one(
            key,
            {
                "$setOnInsert": {
                    **payload,
                    "state": "queued",
                    "attempts": 0,
                    "next_attempt_at": now,
                    "created_at": now,
                    "retry_enabled": retry_enabled,
                }
            },
            upsert=True,
        )
        current = self.collection.find_one(key)
        if any(current[k] != payload[k] for k in ("operation", "payload_ref", "caller")):
            raise ValueError("idempotency key reused for different work")
        return current

    def in_flight(self, worker_id: str, now: datetime) -> int:
        """Leases this worker currently holds. An expired lease is not in flight."""
        return self.collection.count_documents(
            {
                "project_id": "ai26",
                "worker_id": worker_id,
                "state": "running",
                "lease_until": {"$gt": now},
            }
        )

    def claim(self, request: Request, worker: Worker, now: datetime):
        """Atomically claim a task for this worker with lease and idempotency protection."""
        if choose_worker(request, [worker], now).status != "available":
            return None
        # The heartbeat's `in_flight` is what the worker last advertised; this is the authority. Without
        # this check every claim in the same heartbeat window sees the same stale snapshot, so a
        # capacity-1 worker can hold any number of leases when several dispatchers race it (#602).
        if self.in_flight(worker.instance_id, now) >= worker.capacity:
            return None
        token = uuid4().hex
        # A single atomic conditional update serializes claims and fences stale
        # workers, including when duplicate Redis notifications are consumed.
        return self.collection.find_one_and_update(
            {
                "project_id": "ai26",
                "task_id": request.task_id,
                "permission_scope": request.permission_scope,
                "operation": request.operation.value,
                "payload_ref": request.payload_ref,
                "deadline": {"$gt": now},
                "attempts": {"$lt": MAX_ATTEMPTS},
                "$or": [
                    {"state": "queued", "next_attempt_at": {"$lte": now}},
                    {"state": "running", "lease_until": {"$lte": now}},
                ],
            },
            {
                "$set": {
                    "state": "running",
                    "worker_id": worker.instance_id,
                    "boot_id": worker.boot_id,
                    "lease_token": token,
                    "lease_until": min(now + LEASE, request.deadline),
                },
                "$inc": {"attempts": 1},
            },
            return_document=True,
        )

    @staticmethod
    def _lease(task_id, token, now):
        return {
            "project_id": "ai26",
            "task_id": task_id,
            "state": "running",
            "lease_token": token,
            "lease_until": {"$gt": now},
            "deadline": {"$gt": now},
        }

    def renew(self, task_id: str, token: str, deadline: datetime, now: datetime):
        return bool(
            self.collection.update_one(
                {**self._lease(task_id, token, now), "deadline": deadline},
                {"$set": {"lease_until": min(now + LEASE, deadline)}},
            ).modified_count
        )

    def complete(self, task_id: str, token: str, result_ref: str, now: datetime):
        # Caller must persist the immutable result first and only acknowledge
        # notification after this compare-and-set succeeds.
        if not result_ref or len(result_ref) > 128:
            raise ValueError("result reference required")
        return bool(
            self.collection.update_one(
                self._lease(task_id, token, now),
                {"$set": {"state": "succeeded", "result_ref": result_ref, "completed_at": now}},
            ).modified_count
        )

    def due(self, now: datetime, *, limit: int = 100):
        """Bounded recovery scan for explicitly retryable tasks only."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit outside supported range")
        return (
            self.collection.find(
                {
                    "project_id": "ai26",
                    "retry_enabled": True,
                    "deadline": {"$gt": now},
                    "attempts": {"$lt": MAX_ATTEMPTS},
                    "$or": [
                        {"state": "queued", "next_attempt_at": {"$lte": now}},
                        {"state": "running", "lease_until": {"$lte": now}},
                    ],
                }
            )
            .sort("next_attempt_at", 1)
            .limit(limit)
        )

    def defer(self, task_id: str, now: datetime):
        """Defer a pending task to a future retry window by updating ``next_attempt_at``."""
        return bool(
            self.collection.update_one(
                {
                    "project_id": "ai26",
                    "task_id": task_id,
                    "deadline": {"$gt": now + timedelta(hours=1)},
                    "attempts": {"$lt": MAX_ATTEMPTS},
                    "$or": [
                        {"state": "queued", "next_attempt_at": {"$lte": now}},
                        {"state": "running", "lease_until": {"$lte": now}},
                    ],
                },
                {"$set": {"state": "queued", "next_attempt_at": now + timedelta(hours=1)}},
            ).modified_count
        )

    def cancel(self, task_id: str, permission_scope: str, now: datetime):
        """Cancel a queued or in-flight task by updating its state to ``cancelled``."""
        return bool(
            self.collection.update_one(
                {
                    "project_id": "ai26",
                    "task_id": task_id,
                    "permission_scope": permission_scope,
                    "state": {"$in": ["queued", "running"]},
                },
                {"$set": {"state": "cancelled", "completed_at": now}},
            ).modified_count
        )
