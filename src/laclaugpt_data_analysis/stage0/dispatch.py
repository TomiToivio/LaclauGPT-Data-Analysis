"""Stage 1 dispatch enforcement: a held record never starts (#273).

Two checks, because one is not enough:

* **At enqueue** — the record must not be turned into a task at all. Checking only at the worker
  means a held record still occupies the queue and a future change to the worker silently starts it.
* **At worker start** — a task that is already in the queue (published before a policy change, or
  delivered by a retry) must be refused after the claim. Checking only at enqueue means an old
  message is executed by a new worker.

Both are gated by `Stage0Settings.dispatch_enforcement`, which is off by default: this is the code
that makes the rule true, not the decision to turn it on.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping

from .settings import Stage0Settings

LOGGER = logging.getLogger("laclaugpt.stage0.dispatch")

BLOCKED_HOLD = "stage0_hold"
BLOCKED_REJECTED = "stage0_rejected"
BLOCKED_MISSING = "stage0_missing"


@dataclass(frozen=True)
class DispatchDecision:
    allowed: bool
    reason: str = ""

    def __bool__(self) -> bool:
        return self.allowed


def _stage0(record: Any) -> Mapping[str, Any]:
    if isinstance(record, Mapping):
        block = record.get("stage_0")
    else:
        block = getattr(record, "stage_0", None)
    return block if isinstance(block, Mapping) else {}


def _routing(record: Any) -> str:
    return str(_stage0(record).get("routing") or "").casefold()


def guard_enqueue(record: Any, *, settings: Stage0Settings) -> DispatchDecision:
    """May this record become a Stage 1 task?"""
    if not settings.dispatch_enforcement:
        LOGGER.debug("dispatch enforcement off; enqueue allowed")
        return DispatchDecision(True)
    routing = _routing(record)
    if routing == "hold":
        LOGGER.info("stage0 enqueue refused: routing=hold")
        return DispatchDecision(False, BLOCKED_HOLD)
    if routing == "rejected":
        LOGGER.info("stage0 enqueue refused: routing=rejected")
        return DispatchDecision(False, BLOCKED_REJECTED)
    if settings.enabled and not routing:
        # A record that never went through Stage 0 is a rollout gap, not a held record. Refusing it
        # here would stop the pipeline the moment Stage 0 is switched on; the log names it instead,
        # and the freshness/approval preflight still applies.
        LOGGER.warning("stage0 enqueue: record has no stage_0 block (unprocessed)")
    return DispatchDecision(True)


def guard_worker_start(record: Any, *, settings: Stage0Settings) -> DispatchDecision:
    """May this claimed task run? Re-checked because the queue is not a policy boundary."""
    if not settings.dispatch_enforcement:
        LOGGER.debug("dispatch enforcement off; worker start allowed")
        return DispatchDecision(True)
    routing = _routing(record)
    if routing == "hold":
        LOGGER.info("stage0 worker refused a held record")
        return DispatchDecision(False, BLOCKED_HOLD)
    if routing == "rejected":
        LOGGER.info("stage0 worker refused a rejected record")
        return DispatchDecision(False, BLOCKED_REJECTED)
    if settings.enabled and not routing:
        LOGGER.warning("stage0 worker: record has no stage_0 block (unprocessed)")
    return DispatchDecision(True)
