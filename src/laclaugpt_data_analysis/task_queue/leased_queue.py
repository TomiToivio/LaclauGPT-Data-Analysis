"""Opt-in cross-host exclusion for bounded AI26 worker cycles.

A Redis stream can contain duplicate deliveries for a handoff. The lease is
therefore keyed by handoff identity, not stream message ID. A busy delivery is
left pending rather than acknowledged; it can be retried after lease expiry.
"""

from __future__ import annotations

import hashlib
import uuid

from .models import ClaimedTask
from .redis_queue import RedisStreamQueue

LEASE_SECONDS = 10_800


class LeasedRedisStreamQueue(RedisStreamQueue):
    """Require an externally enforced cycle deadline shorter than the lease."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._leases: dict[str, tuple[str, str]] = {}

    def _decode_or_quarantine(self, message_id, values) -> ClaimedTask | None:
        claimed = super()._decode_or_quarantine(message_id, values)
        if claimed is None:
            return None
        digest = hashlib.sha256(claimed.task.idempotency_key.encode()).hexdigest()
        key = f"{self.stream}:work-lease:{digest}"
        token = uuid.uuid4().hex
        if not self.redis.set(key, token, nx=True, ex=LEASE_SECONDS):
            return None
        self._leases[claimed.message_id] = (key, token)
        return claimed

    def ack(self, message_id: str) -> None:
        lease = self._leases.get(message_id)
        if not lease:
            # Quarantine of malformed deliveries does not acquire a work lease.
            super().ack(message_id)
            return
        key, token = lease
        # A stale owner must neither acknowledge the successor's delivery nor
        # delete its lease. Settle both keys atomically on the shared Redis.
        self.redis.eval(
            "if redis.call('GET', KEYS[1]) == ARGV[1] then "
            "redis.call('XACK', KEYS[2], ARGV[2], ARGV[3]); "
            "return redis.call('DEL', KEYS[1]) else return 0 end",
            2,
            key,
            self.stream,
            token,
            self.group,
            message_id,
        )
        self._leases.pop(message_id)
