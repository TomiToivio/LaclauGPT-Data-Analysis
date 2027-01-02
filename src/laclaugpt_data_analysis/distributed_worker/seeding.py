"""Seeding the ready tasks from Collection handoffs, with the seed disposition classes and budget refund limit."""

from __future__ import annotations

import inspect
import logging
from typing import Any, Sequence

from .. import tiktok_pilot
from ..live_scheduling import ModalityQueue
from ..llm.structured_output import structured_output_ceiling
from ..provider_capacity import (
    backoff_minutes,
)
from ..task_queue import (
    DurableTaskStore,
    TaskQueue,
)
from .handoff import MongoCollectionHandoff
from .manifest import WorkerBinding

logger = logging.getLogger(__name__)

#: How many times one worker run will refund and re-queue the same task before leaving it to the next
#: seed cycle. Re-queueing immediately is right for a short outage and wrong for a long one, where it
#: would spin on the same document for the whole cycle; the ready handoff is still ready next cycle.
INFRASTRUCTURE_REFUND_LIMIT = 2

#: How many rejected handoffs a single seeding pass names individually before summarising the rest.
#: One bad row must be visible, but a corpus-wide identity regression must not fill the log.
_REJECTION_DETAIL_LIMIT = 20

#: What a seed cycle found when it published nothing. A cycle that publishes
#: nothing is not one situation but several, and before #382 they were
#: indistinguishable in the cron log.
SEED_SEEDED = "seeded"

SEED_BUDGET_ZERO = "budget_zero"

SEED_UPSTREAM_EMPTY = "upstream_empty"

SEED_ALL_REJECTED = "all_rejected"

SEED_NO_NEW_WORK = "no_new_work"

SEED_CAPACITY_DEFERRED = "capacity_deferred"


def _maybe_rearm_terminal_failure_for_higher_budget(
    durable_store: DurableTaskStore, idempotency_key: str
) -> int:
    """Best-effort compatibility hook for stores that support #321 auto-rearm."""
    rearm = getattr(durable_store, "rearm_terminal_failure_if_budget_increased", None)
    if not callable(rearm):
        return 0
    return int(rearm(idempotency_key, structured_output_ceiling()))


def seed_disposition(diagnostics: dict[str, int]) -> str:
    """Classify a seed cycle from its counts, without touching a queue or a store.

    ``upstream_empty`` is the one that matters: it means Collection handed over
    nothing for this run at all, so an idle analysis cycle is *not* evidence that
    the corpus is fully analysed. It may equally mean the frozen run id, the
    project id, or the Phase 1 date window no longer matches what Collection is
    publishing -- a pipeline that is silently reading nothing looks exactly like a
    pipeline with nothing left to do.

    ``all_rejected`` is its mirror image and must not be confused with it: rows *did*
    arrive, and every one of them was refused. Reporting that as "no new work" would
    turn an identity regression into a quiet queue.

    This is the complement of the handoff quarantine: the quarantine names rows that
    arrived and could not be used, this names what the zero means.
    """
    if diagnostics.get("capacity_deferred", 0) > 0 and diagnostics.get("published", 0) == 0:
        # Nothing was published because the provider refused this work recently, not because the
        # corpus is analysed. Saying so keeps a capacity outage from reading as a finished corpus.
        return SEED_CAPACITY_DEFERRED
    if diagnostics.get("published", 0) > 0:
        return SEED_SEEDED
    if diagnostics.get("limit", 0) < 1:
        return SEED_BUDGET_ZERO
    if diagnostics.get("examined", 0) == 0:
        return SEED_UPSTREAM_EMPTY
    if diagnostics.get("rejected", 0) > 0 and diagnostics["rejected"] >= diagnostics["examined"]:
        return SEED_ALL_REJECTED
    return SEED_NO_NEW_WORK


def _accepts_keyword(func: Any, name: str) -> bool:
    """Does ``func`` accept ``name`` as a keyword (explicitly or via ``**kwargs``)?"""
    try:
        parameters = inspect.signature(func).parameters
    except (TypeError, ValueError):  # builtins and C callables: assume yes rather than refuse work
        return True
    if name in parameters:
        return True
    return any(parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values())


def _task_and_route(
    binding: WorkerBinding,
    handoff: MongoCollectionHandoff,
    queue: TaskQueue,
    envelope: dict[str, Any],
) -> tuple[Any, Any]:
    """Build the task for one handoff and resolve its modality route.

    Raises KeyError, TypeError or ValueError for a handoff that cannot become a task;
    the caller quarantines it rather than letting one malformed row stop the pass (#382).
    """
    task = binding.task_from_handoff(envelope)
    if (
        tiktok_pilot.pilot_run(getattr(task, "run_id", ""))
        or envelope.get("collection_id") == tiktok_pilot.SAMPLE
    ):
        if not tiktok_pilot.pilot_run(getattr(task, "run_id", "")):
            raise ValueError("Pilot cannot enter the normal queue")
        record = handoff.resolve(task.record_ref)
        if not tiktok_pilot.is_pilot(record):
            raise ValueError("Non-pilot record in pilot queue")
    route = None
    if isinstance(queue, ModalityQueue):
        try:
            route = queue.resolve_route(task)
        except (KeyError, TypeError, ValueError):
            raise ValueError("invalid or unsupported canonical live record") from None
    return task, route


def _record_rejection(
    rejected: list[dict[str, str]] | None,
    envelope: dict[str, Any],
    exc: Exception,
    sequence: int,
) -> None:
    """Name one rejected handoff: append it, and log the first few individually."""
    record = {
        "handoff_key": str(envelope.get("handoff_key") or ""),
        "run_id": str(envelope.get("run_id") or ""),
        "reason": f"{type(exc).__name__}: {exc}",
    }
    if rejected is not None:
        rejected.append(record)
    if sequence <= _REJECTION_DETAIL_LIMIT:
        logger.warning(
            "AI26 handoff quarantined at seed: handoff_key=%s reason=%s "
            "(it stays ready upstream and is retried next cycle)",
            record["handoff_key"] or "<missing>",
            record["reason"],
        )


def _skip_disposition(
    handoff: MongoCollectionHandoff,
    durable_store: DurableTaskStore,
    task: Any,
    *,
    fingerprint: str,
    counts: dict[str, Any],
) -> str | None:
    """Why this valid task is not published in this pass, or None when it is new work.

    The disposition keys are the ones ``seed_disposition`` reads to explain an empty pass.
    """
    ledger = getattr(handoff, "relevance", None)
    if getattr(handoff, "step0_required", False) and ledger is not None and ledger.excluded(task):
        return "non_relevant"
    if durable_store.has_result(task.idempotency_key, fingerprint):
        return "already_analyzed"
    deferral = getattr(durable_store, "has_capacity_deferral", None)
    if deferral is not None and deferral(task.idempotency_key, within_minutes=backoff_minutes()):
        return "capacity_deferred"
    if durable_store.has_terminal_failure(task.idempotency_key):
        rearmed = _maybe_rearm_terminal_failure_for_higher_budget(
            durable_store, task.idempotency_key
        )
        if rearmed:
            counts["rearmed"] += rearmed
            logger.info(
                "Automatically re-armed %s terminal truncation failure record(s) "
                "for %s during seed after structured-output ceiling increase",
                rearmed,
                task.idempotency_key,
            )
        if durable_store.has_terminal_failure(task.idempotency_key):
            return "terminal_failure"
    return None


def seed_ready_tasks(
    binding: WorkerBinding,
    handoff: MongoCollectionHandoff,
    queue: TaskQueue,
    durable_store: DurableTaskStore,
    *,
    limit: int,
    page_size: int | None = None,
    fingerprint: str = "",
    rejected: list[dict[str, str]] | None = None,
    diagnostics: dict[str, int] | None = None,
    backfill_limit: int = 0,
    backfill_exclude_platforms: Sequence[str] | None = None,
) -> int:
    """Queue ready handoffs, quarantining any that cannot become a task (issue #382).

    A ready handoff that is missing its identity -- no ``source_url`` or no ``handoff_key`` -- raises inside
    :meth:`WorkerBinding.task_from_handoff`. Before this change that exception propagated out of
    the whole seeding pass, so **one malformed row stopped every remaining record in the batch and
    every later tick re-read the same row and failed again**: the pipeline stalled until a human
    noticed, and the stall looked like an idle cycle rather than a refusal.

    The upstream Multimodal-Analysis fixes #299, #303 and #304 all describe this class from three
    angles: one unidentifiable media row crashed a country batch, identity had to be *recovered*
    where it was provable, and rows that could not be identified at all had to be quarantined with
    an audit rather than dropped or allowed to block the job.

    So a rejected handoff is now **skipped, named and counted** -- never silently discarded, because
    it stays in the collection and stays visible:

    * if ``rejected`` is given, one record per rejection is appended with the handoff key and the
      reason, so a caller can persist or report it;
    * the first :data:`_REJECTION_DETAIL_LIMIT` are logged individually and the remainder summed,
      so a systemic failure is loud once rather than loud ten thousand times;
    * seeding continues, and the record stays ``ready`` upstream, so the next tick retries it. A
      quarantine is not a deletion.

    The two out-parameters answer different halves of the same question. ``rejected`` explains rows
    that *arrived and could not be used*. ``diagnostics`` explains a pass that published **nothing**,
    where the counts behind the zero are the whole answer: work already done at this generation,
    permanent failures, a zero budget, or nothing handed over at all. Without it those cases were
    the same empty log line. See :func:`seed_disposition`.

    Return value stays the number of tasks **published**, so the meaning a caller already relies on
    is unchanged.
    """
    counts = {
        "limit": max(limit, 0),
        "examined": 0,
        "published": 0,
        "already_analyzed": 0,
        "terminal_failure": 0,
        # #569: ready work the provider refused within the backoff window, so a capacity outage is
        # visible in the seed disposition instead of looking like an empty ready set.
        "capacity_deferred": 0,
        "rearmed": 0,
        "rejected": 0,
        # #429: the drain the priority order cannot reach. Reported every cycle so the pool is
        # measurable from the log instead of needing a separate daily query.
        "backfill_limit": max(min(backfill_limit, limit), 0),
        "backfill_examined": 0,
        "backfill_published": 0,
        "backfill_oldest_published_at": "",
    }
    rejections = 0
    try:
        if limit < 1:
            return 0
        batch_size = max(1, page_size or limit)

        def publish_envelope(envelope: dict[str, Any], *, backfill: bool) -> bool:
            """Publish one handoff if it is genuinely new work. Returns True when published."""
            nonlocal rejections
            try:
                task, route = _task_and_route(binding, handoff, queue, envelope)
            except (KeyError, TypeError, ValueError) as exc:
                rejections += 1
                _record_rejection(rejected, envelope, exc, rejections)
                return False
            disposition = _skip_disposition(
                handoff, durable_store, task, fingerprint=fingerprint, counts=counts
            )
            if disposition is not None:
                counts[disposition] = counts.get(disposition, 0) + 1
                return False
            if isinstance(queue, ModalityQueue):
                queue.publish_routed(task, route)
            else:
                queue.publish(task)
            counts["published"] += 1
            if backfill:
                counts["backfill_published"] += 1
                published_at = str(envelope.get("published_at") or "")
                if published_at and not counts["backfill_oldest_published_at"]:
                    counts["backfill_oldest_published_at"] = published_at
            return True

        def walk(fetch, *, quota: int, backfill: bool) -> None:
            """Walk one ordering until the cycle's budget is spent or the frame ends."""
            offset = 0
            while counts["published"] < quota:
                envelopes = fetch(limit=batch_size, offset=offset)
                if not envelopes:
                    break
                offset += len(envelopes)
                if backfill:
                    counts["backfill_examined"] += len(envelopes)
                else:
                    counts["examined"] += len(envelopes)
                for envelope in envelopes:
                    publish_envelope(envelope, backfill=backfill)
                    if counts["published"] >= quota:
                        break
                if len(envelopes) < batch_size:
                    break

        # #429: the oldest waiting documents get a reserved slice of the budget *first*, because the
        # priority walk below spends everything it is given inside the highest tier it can reach. A
        # reserved slice is what turns "never reached" into "draining at N per cycle"; without it,
        # ordering alone still loses to a tier that receives new work every hour.
        backfill_reader = getattr(handoff, "oldest_ready_handoffs", None)
        backfill_quota = min(max(backfill_limit, 0), limit)
        if getattr(handoff, "live_route", "") and not tiktok_pilot.pilot_run(
            binding.manifest.run_id
        ):
            backfill_quota = 0
            counts["backfill_limit"] = 0
        backfill_excluded = [
            str(name).strip() for name in (backfill_exclude_platforms or []) if str(name).strip()
        ]
        counts["backfill_excluded_platforms"] = len(backfill_excluded)
        if backfill_quota and callable(backfill_reader):
            # #433: the reserved slice must be reachable by the pool it was created for. An exclusion is
            # passed only when configured, so a reader that does not implement it keeps working and the
            # default behaviour is exactly the pre-#433 behaviour.
            reader_kwargs: dict[str, Any] = {}
            if backfill_excluded:
                if _accepts_keyword(backfill_reader, "exclude_platforms"):
                    reader_kwargs["exclude_platforms"] = backfill_excluded
                    logger.info(
                        "AI26 backfill slice excludes platform(s) %s for the oldest-first walk (#433)",
                        ", ".join(backfill_excluded),
                    )
                else:
                    logger.warning(
                        "AI26 backfill exclusion requested (%s) but this handoff reader cannot skip a "
                        "platform; the reserved slice keeps its pre-#433 ordering",
                        ", ".join(backfill_excluded),
                    )
            walk(
                lambda **kwargs: backfill_reader(
                    binding.manifest.run_id, **kwargs, **reader_kwargs
                ),
                quota=backfill_quota,
                backfill=True,
            )
        elif backfill_quota:
            logger.warning(
                "AI26 backfill requested (%d of %d) but this handoff reader cannot walk the frame "
                "oldest-first; the never-analysed tail will not drain this cycle",
                backfill_quota,
                limit,
            )

        walk(
            lambda **kwargs: handoff.ready_handoffs(binding.manifest.run_id, **kwargs),
            quota=limit,
            backfill=False,
        )
        counts["rejected"] = rejections
        if rejections > _REJECTION_DETAIL_LIMIT:
            logger.error(
                "AI26 handoff quarantine: %d ready handoff(s) could not become tasks this cycle; "
                "%d named individually above, %d more suppressed. They remain ready upstream and "
                "will be retried, so this will repeat every cycle until the identities are repaired.",
                rejections,
                _REJECTION_DETAIL_LIMIT,
                rejections - _REJECTION_DETAIL_LIMIT,
            )
        return counts["published"]
    finally:
        if diagnostics is not None:
            diagnostics.clear()
            diagnostics.update(counts)
