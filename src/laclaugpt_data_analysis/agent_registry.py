"""Redis liveness and atomic reference-only dispatch for the optional Hermes pool."""

from dataclasses import dataclass
from uuid import uuid4

from .agent_contract import HEARTBEAT_TTL, PREFIX, Worker, choose_worker

# Standalone Redis: all keys belong to the authenticated AI26 service.
# Compare the exact heartbeat observed by Python before reserving capacity.
# Reservations are independent of heartbeat updates and expire after worker loss.
_RESERVE = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
if redis.call('EXISTS', KEYS[2]) == 1 then return 2 end
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2])/1000000
local expires = math.min(now + tonumber(ARGV[2]), tonumber(ARGV[3]))
if expires <= now then return 0 end
redis.call('ZREMRANGEBYSCORE', KEYS[3], '-inf', now)
if redis.call('ZCARD', KEYS[3]) >= tonumber(ARGV[4]) then return 0 end
redis.call('XADD', KEYS[4], '*', 'task_id', ARGV[5],
           'reservation', ARGV[6], 'boot_id', ARGV[7])
redis.call('SET', KEYS[2], ARGV[6], 'PX', math.max(1, math.floor((expires-now)*1000)))
redis.call('ZADD', KEYS[3], expires, ARGV[6])
redis.call('EXPIRE', KEYS[3], tonumber(ARGV[2]) + 1)
return 1
"""

_RENEW = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2])/1000000
local expires = math.min(now + tonumber(ARGV[2]), tonumber(ARGV[3]))
if expires <= now or tonumber(redis.call('ZSCORE', KEYS[2], ARGV[1]) or 0) <= now then return 0 end
redis.call('PEXPIRE', KEYS[1], math.max(1, math.floor((expires-now)*1000)))
redis.call('ZADD', KEYS[2], expires, ARGV[1])
redis.call('EXPIRE', KEYS[2], tonumber(ARGV[2]) + 1)
return 1
"""

_RELEASE = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('DEL', KEYS[1])
redis.call('ZREM', KEYS[2], ARGV[1])
return 1
"""


@dataclass(frozen=True)
class Dispatch:
    """Atomic dispatch result: status code and optional assigned worker ID."""
    status: str
    worker_id: str | None = None
    boot_id: str | None = None
    reservation: str | None = None


class AgentRegistry:
    """Redis-backed atomic dispatch and heartbeat tracker for the Hermes agent pool."""
    def __init__(self, redis_client):
        self.redis = redis_client

    def heartbeat(self, worker: Worker):
        """Publish a TTL'd heartbeat for a registered worker instance."""
        self.redis.set(
            f"{PREFIX}:workers:{worker.instance_id}",
            worker.model_dump_json(),
            ex=HEARTBEAT_TTL,
        )

    def _snapshots(self):
        from pydantic import ValidationError

        result = []
        for key in self.redis.scan_iter(match=f"{PREFIX}:workers:*", count=100):
            value = self.redis.get(key)
            if value:
                try:
                    result.append((Worker.model_validate_json(value), value))
                except ValidationError:
                    continue
        return result

    def workers(self):
        """Return all workers from the latest Redis snapshot (heartbeat not expired)."""
        return [worker for worker, _ in self._snapshots()]

    def select(self, request, now):
        """Pick the best available worker for a dispatch request using the contract strategy."""
        return choose_worker(request, self.workers(), now)

    @staticmethod
    def _task_key(task_id):
        return f"{PREFIX}:reservation:{task_id}"

    @staticmethod
    def _slots(worker_id, boot_id):
        return f"{PREFIX}:slots:{worker_id}:{boot_id}"

    def dispatch(self, request, now):
        """Reserve and notify one compatible worker in a single Redis operation.

        Call only after durable TaskStore.submit; dispatch the canonical stored
        task ID, not a new ID from a repeated idempotency key. A notification is
        not permission to execute: the worker must win the Mongo fenced claim.
        Redis errors propagate so the caller can apply the operation fallback.
        """
        if now >= request.deadline:
            return Dispatch("expired")
        if self.redis.get(self._task_key(request.task_id)):
            return Dispatch("already_dispatched")
        snapshots = self._snapshots()
        remaining = [worker for worker, _ in snapshots]
        raw = {worker.instance_id: value for worker, value in snapshots}
        while remaining:
            decision = choose_worker(request, remaining, now)
            if decision.status != "available":
                return Dispatch("busy" if len(remaining) < len(snapshots) else decision.status)
            worker = next(w for w in remaining if w.instance_id == decision.worker_id)
            remaining.remove(worker)
            token = uuid4().hex
            outcome = self.redis.eval(
                _RESERVE,
                4,
                f"{PREFIX}:workers:{worker.instance_id}",
                self._task_key(request.task_id),
                self._slots(worker.instance_id, worker.boot_id),
                f"{PREFIX}:{worker.instance_id}:requests",
                raw[worker.instance_id],
                HEARTBEAT_TTL,
                request.deadline.timestamp(),
                worker.capacity - worker.in_flight,
                request.task_id,
                token,
                worker.boot_id,
            )
            if outcome == 1:
                return Dispatch("dispatched", worker.instance_id, worker.boot_id, token)
            if outcome == 2:
                return Dispatch("already_dispatched")
        return Dispatch("busy" if snapshots else choose_worker(request, [], now).status)

    def renew(self, task_id, dispatch, deadline):
        """Refresh a reservation while its durable worker lease remains valid."""
        if not all((dispatch.worker_id, dispatch.boot_id, dispatch.reservation)):
            return False
        return bool(
            self.redis.eval(
                _RENEW,
                2,
                self._task_key(task_id),
                self._slots(dispatch.worker_id, dispatch.boot_id),
                dispatch.reservation,
                HEARTBEAT_TTL,
                deadline.timestamp(),
            )
        )

    def release(self, task_id, dispatch):
        """Release only the exact reservation, after durable completion/failure."""
        if not all((dispatch.worker_id, dispatch.boot_id, dispatch.reservation)):
            return False
        return bool(
            self.redis.eval(
                _RELEASE,
                2,
                self._task_key(task_id),
                self._slots(dispatch.worker_id, dispatch.boot_id),
                dispatch.reservation,
            )
        )
