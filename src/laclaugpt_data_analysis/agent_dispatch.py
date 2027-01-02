"""Wire durable AI26 tasks to the optional atomic Hermes dispatcher."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from .agent_contract import Request, fallback

DispatchStatus = Literal["disabled", "dispatched", "deferred", "local", "unavailable", "completed"]

_FALLBACK_STATUS: dict[str, DispatchStatus] = {
    "direct_rag": "local",
    "defer_one_hour": "deferred",
    "unavailable": "unavailable",
}


@dataclass(frozen=True)
class Dispatch:
    """Status of an AI task dispatch decision (Hermes agent or local fallback).

    The :attr:`dispatched` property provides a convenient boolean shortcut for
    checking whether the request was sent to a Hermes worker rather than
    handled locally.
    """

    status: DispatchStatus
    reason: str
    worker_id: str | None = None
    task_id: str | None = None

    @property
    def dispatched(self) -> bool:
        return self.status == "dispatched"


def durable_request(document: dict) -> Request:
    """Read the original immutable envelope, ignoring Mongo lifecycle metadata."""
    return Request.model_validate(
        {key: document[key] for key in Request.model_fields if key in document}
    )


def _redis_errors() -> tuple[type[Exception], ...]:
    # Redis is optional; do not mask programming/schema errors.
    try:
        from redis.exceptions import RedisError
    except ImportError:
        return (OSError,)
    return (OSError, RedisError)


def dispatch(
    request: Request,
    *,
    registry,
    store,
    now: datetime,
    scheduled: bool = False,
) -> Dispatch:
    """Persist scheduled work even if offline; publish through the atomic registry only.

    No independent publisher is accepted: reservation and stream notification
    must be a single operation. Disabled mode never contacts either service.
    """
    if registry is None:
        return Dispatch(status="disabled", reason="optional agents are not configured")

    mapped = _FALLBACK_STATUS[fallback(request.operation, scheduled=scheduled)]
    if request.deadline <= now:
        return Dispatch(status="unavailable", reason="request expired")

    document = None
    try:
        # Avoid creating interactive work when the pool is known unavailable.
        # Deferred work must first be durable even if Redis is unreachable.
        if mapped == "deferred":
            document = store.submit(request, now, retry_enabled=True)
        else:
            decision = registry.select(request, now)
            if decision.status != "available":
                return Dispatch(status=mapped, reason=f"no worker: {decision.status}")
            document = store.submit(request, now)

        canonical = durable_request(document)
        if document["state"] == "succeeded":
            return Dispatch("completed", "existing durable result", task_id=canonical.task_id)
        if document["state"] in {"failed", "cancelled", "expired"}:
            return Dispatch("unavailable", f"task {document['state']}", task_id=canonical.task_id)
        if document["state"] == "running" and document["lease_until"] > now:
            return Dispatch("dispatched", "existing live lease", task_id=canonical.task_id)
        if document["state"] == "queued" and document["next_attempt_at"] > now:
            return Dispatch("deferred", "scheduled retry not due", task_id=canonical.task_id)

        outcome = registry.dispatch(canonical, now)
        if outcome.status in {"dispatched", "already_dispatched"}:
            return Dispatch("dispatched", outcome.status, outcome.worker_id, canonical.task_id)
        reason = outcome.status
    except _redis_errors():
        reason = "transport unavailable"

    if mapped == "deferred":
        if document is None:
            # A durable store failure must never be reported as a scheduled retry.
            return Dispatch("unavailable", "durable submission unavailable")
        canonical = durable_request(document)
        if store.defer(canonical.task_id, now):
            return Dispatch("deferred", reason, task_id=canonical.task_id)
        return Dispatch("unavailable", "retry not persisted", task_id=canonical.task_id)
    return Dispatch(mapped, reason)


def retry_due(*, registry, store, now: datetime, limit: int = 100) -> list[Dispatch]:
    """One bounded scheduler cycle; the supervisor decides when to call it."""
    if registry is None:
        return []
    return [
        dispatch(durable_request(document), registry=registry, store=store, now=now, scheduled=True)
        for document in store.due(now, limit=limit)
    ]
