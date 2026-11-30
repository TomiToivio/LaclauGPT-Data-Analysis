"""Dispatch one AI26 task to a live Hermes worker, or take the documented fallback.

Three parts of the optional agent pool already existed and never spoke to each other: the availability
policy (:func:`choose_worker`), the durable queue (:class:`TaskStore`) and the fallback contract
(:func:`fallback`). ``AgentRegistry.select`` and ``fallback`` had no callers at all, so "availability-aware
dispatch" was a library of parts rather than a behaviour.

This module is the wiring. It deliberately makes no decision about *whether* the pool is enabled — the
caller passes ``registry=None`` — and the disabled path must not touch Redis, Mongo or the network, because
the baseline Collection/Analysis/Visualization pipeline may never depend on optional agents.

Durability is not this module's job: the notification carries identifiers only, and the worker must still
win an atomic lease in :class:`TaskStore` before doing any work.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Literal

from .agent_contract import Request, fallback

DispatchStatus = Literal["disabled", "dispatched", "deferred", "local", "unavailable"]

#: How a fallback string from the contract reads to a caller deciding what to do next.
_FALLBACK_STATUS: dict[str, DispatchStatus] = {
    "direct_rag": "local",
    "defer_one_hour": "deferred",
    "unavailable": "unavailable",
}


@dataclass(frozen=True)
class Dispatch:
    """What happened to one request, and what the caller should do about it."""

    status: DispatchStatus
    reason: str
    worker_id: str | None = None

    @property
    def dispatched(self) -> bool:
        return self.status == "dispatched"


def dispatch(
    request: Request,
    *,
    registry,
    store,
    publish: Callable[[str, Request], None],
    now: datetime,
    scheduled: bool = False,
) -> Dispatch:
    """Route ``request`` to one compatible live worker, or return its fallback.

    ``registry=None`` means the optional pool is not configured: the caller already has the baseline
    pipeline, so nothing is selected, stored or published (#602 "prove optional disabled behaviour").
    """
    if registry is None:
        return Dispatch(status="disabled", reason="optional agents are not configured")

    decision = registry.select(request, now)
    if decision.status != "available" or not decision.worker_id:
        mapped = _FALLBACK_STATUS.get(
            fallback(request.operation, scheduled=scheduled), "unavailable"
        )
        return Dispatch(status=mapped, reason=f"no worker: {decision.status}")

    # Durable state before the notification. A worker that never sees the message can still find the task,
    # and a worker that sees it twice is fenced by the lease in TaskStore.claim.
    store.submit(request, now)
    publish(decision.worker_id, request)
    return Dispatch(status="dispatched", reason="selected", worker_id=decision.worker_id)
