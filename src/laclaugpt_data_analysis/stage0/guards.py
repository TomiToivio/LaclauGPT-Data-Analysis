"""Two dispatch guards, because one is not a boundary (#273).

A held record must never start Stage 1. That is true at two different moments, and each one has its
own failure mode:

* **at enqueue** — if the check lives only in the worker, a held record still becomes a task, and a
  later change to the worker silently starts it;
* **at worker start** — if the check lives only at enqueue, a message published before a policy
  change, or re-delivered after a retry, is executed by a worker that never saw the check.

Both call `preflight.check_dispatch`, which owns freshness, approval, security and processing state.
These functions only do what preflight deliberately does not: dig `stage_0.routing` out of the record
and read the publication time from whichever field the collector actually wrote.

Both are gated by `LACLAUGPT_STAGE0_DISPATCH` (`SwitchState.dispatch`), which is **off**: this module
is how the rule would be enforced, not a decision to enforce it today.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Mapping

from .preflight import DispatchVerdict, check_dispatch
from .switches import SwitchState

LOGGER = logging.getLogger("laclaugpt.stage0.guards")


def _block(record: Any) -> Mapping[str, Any]:
    block = (
        record.get("stage_0") if isinstance(record, Mapping) else getattr(record, "stage_0", None)
    )
    return block if isinstance(block, Mapping) else {}


def _published_at(record: Mapping[str, Any], block: Mapping[str, Any]) -> Any:
    """The record's own publication time, from the first field that actually carries one."""
    for value in (
        record.get("published_at"),
        block.get("published_at"),
        (record.get("source") or {}).get("created_at")
        if isinstance(record.get("source"), Mapping)
        else None,
        (record.get("provenance") or {}).get("captured_at")
        if isinstance(record.get("provenance"), Mapping)
        else None,
    ):
        if value:
            return value
    return None


def _flat(record: Mapping[str, Any]) -> dict[str, Any]:
    block = _block(record)
    flat = dict(record)
    flat["routing"] = record.get("routing") or block.get("routing") or ""
    flat["published_at"] = _published_at(record, block)
    if block.get("review_history") and not flat.get("review_history"):
        flat["review_history"] = block["review_history"]
    return flat


def guard_enqueue(
    record: Mapping[str, Any], *, state: SwitchState, now: datetime | None = None
) -> DispatchVerdict:
    """May this record become a Stage 1 task?"""
    if not state.dispatch:
        LOGGER.debug("dispatch enforcement off; enqueue allowed")
        return DispatchVerdict(True)
    verdict = check_dispatch(_flat(record), now=now)
    if not verdict:
        LOGGER.info("stage0 enqueue refused: %s", ",".join(verdict.reason_codes))
    return verdict


def guard_worker_start(
    record: Mapping[str, Any], *, state: SwitchState, now: datetime | None = None
) -> DispatchVerdict:
    """May this already-claimed task run? Re-checked, never assumed from the enqueue verdict."""
    if not state.dispatch:
        LOGGER.debug("dispatch enforcement off; worker start allowed")
        return DispatchVerdict(True)
    verdict = check_dispatch(_flat(record), now=now)
    if not verdict:
        LOGGER.info("stage0 worker refused a claimed task: %s", ",".join(verdict.reason_codes))
    return verdict
