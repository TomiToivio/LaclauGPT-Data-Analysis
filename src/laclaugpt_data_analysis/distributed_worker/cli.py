"""Command line entry point and bounded cycle runner for the AI26 distributed worker."""

from __future__ import annotations

import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import roihu_profile, tiktok_pilot
from ..ai26_taxonomy_telemetry import summarise_and_write
from ..config import Settings, load_settings
from ..debug_mode import configure_logging
from ..live_scheduling import ModalityQueue
from ..phase1_laskin_runtime import load_ai26_runtime_policy
from ..provider_capacity import (
    CAPACITY_OUTCOME,
    EXIT_PROVIDER_UNAVAILABLE,
    abort_after,
    backoff_minutes,
)
from ..social_semiotic import drain_taxonomy_substitutions
from ..stages.video import media_enabled
from ..task_queue import (
    TaskQueue,
    TaskWorker,
    durable_store_from_settings,
    redis_queue_from_settings,
)
from .handler import AI26Handler, AI26TaskWorker
from .handoff import MongoCollectionHandoff
from .manifest import WorkerBinding, ai26_generation_fingerprint, enforce_local_model
from .seeding import SEED_UPSTREAM_EMPTY, seed_disposition, seed_ready_tasks

logger = logging.getLogger(__name__)


def build_worker(
    binding: WorkerBinding, settings: Settings
) -> tuple[TaskWorker, MongoCollectionHandoff]:
    binding.validate_runtime_code()
    enforce_local_model(binding.manifest)
    policy = load_ai26_runtime_policy()
    if settings.project_id != binding.manifest.project_id:
        raise ValueError("settings project_id does not match frozen run manifest")
    if settings.project_id != policy.study_id:
        raise ValueError("settings project_id does not match canonical Phase 1 AI26 profile")
    if tiktok_pilot.pilot_run(binding.manifest.run_id):
        tiktok_pilot.require_roihu()
    handoff = MongoCollectionHandoff(settings, not_before=policy.date_after)
    queue: TaskQueue
    if getattr(handoff, "live_route", "") and not tiktok_pilot.pilot_run(binding.manifest.run_id):
        if os.environ.get("LACLAUGPT_AI26_SHARED_LEASE") != "1":
            raise ValueError("live scheduling requires the shared AI26 lease")

        def stream(route: str) -> TaskQueue:
            return redis_queue_from_settings(
                settings,
                run_id=binding.manifest.run_id + ":live-v1:" + route,
                worker_id=binding.worker_id,
            )

        queue = ModalityQueue(
            stream("text"),
            stream("video") if handoff.live_route == "video-first" else None,
            handoff.live_task_route,
        )
    else:
        queue = redis_queue_from_settings(
            settings,
            run_id=binding.manifest.run_id,
            worker_id=binding.worker_id,
        )
    durable = durable_store_from_settings(settings, run_id=binding.manifest.run_id)
    worker_provenance = {**binding.provenance(), **policy.provenance()}
    fingerprint = (
        ai26_generation_fingerprint(model=binding.manifest.model)
        if roihu_profile.enabled()
        else ai26_generation_fingerprint()
    )
    worker_provenance = {**worker_provenance, "generation_fingerprint": fingerprint}
    handler = AI26Handler(binding, settings, handoff)
    if getattr(handoff, "live_route", "") == "video-first" and not tiktok_pilot.pilot_run(
        binding.manifest.run_id
    ):
        if not media_enabled(handler.context):
            raise ValueError("video-first requires an explicitly media-enabled Analysis profile")
    worker = AI26TaskWorker(
        queue=queue,
        durable_store=durable,
        handler=handler,
        worker_id=binding.worker_id,
        provenance=worker_provenance,
        validator=binding.validate_task,
        generation_fingerprint=fingerprint,
    )
    return worker, handoff


def _cycle_exit_code(counts: dict[str, int]) -> int:
    if counts.get("provider_unavailable", 0):
        return 75  # EX_TEMPFAIL: provider capacity, not watchdog timeout
    failures = counts.get("retry", 0) + counts.get("dead-letter", 0)
    if counts.get("completed", 0) + counts.get("skipped", 0) == 0 and failures > 0:
        return 1
    if counts.get("seeded", 0) > 0 and counts.get("completed", 0) + counts.get("skipped", 0) == 0:
        return 1
    return 0


def _write_ai26_progress(counts: dict[str, int], phase: str) -> None:
    """Best-effort, private count-only progress checkpoint (#512), never a liveness claim.

    A task may spend many minutes inside its first model call, so a stale checkpoint
    is a diagnostic signal only, not sufficient grounds to terminate a worker.
    """
    target = os.environ.get("LACLAUGPT_AI26_PROGRESS_PATH", "").strip()
    if not target:
        return
    path = Path(target)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temporary.open("w", encoding="utf-8") as stream:
            os.chmod(temporary, 0o600)
            json.dump(
                {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "phase": phase,
                    "pid": os.getpid(),
                    "claims": counts.get("claims", 0),
                    "completed": counts.get("completed", 0),
                    "duplicate": counts.get("duplicate", 0),
                    "retry": counts.get("retry", 0),
                    "dead_letter": counts.get("dead-letter", 0),
                },
                stream,
                sort_keys=True,
            )
            stream.write("\n")
        os.replace(temporary, path)
    except OSError as exc:
        logger.warning("AI26 progress checkpoint unavailable: %s", type(exc).__name__)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _run_bounded_cycle(
    worker: TaskWorker,
    *,
    max_tasks: int,
    reclaim_idle_ms: int | None,
    max_claims: int | None = None,
    seeded: int = 0,
    provider_abort_after: int | None = None,
) -> tuple[dict[str, int], dict[str, int]]:
    """Run a bounded cycle where duplicate claims do not consume the work budget.

    max_tasks bounds non-duplicate outcomes (completed/retry/dead-letter).
    max_claims independently caps queue scanning so a pathological stale stream
    cannot create an unbounded cycle.
    """
    work_limit = max(max_tasks, 0)
    claim_limit = max(max_claims, 0) if max_claims is not None else max(1000, work_limit * 100)
    counts = {
        "completed": 0,
        "duplicate": 0,
        "retry": 0,
        "dead-letter": 0,
        "quarantined": 0,
        "idle": 0,
        "seeded": max(seeded, 0),
        "claims": 0,
        "resume_invalidated": 0,
        CAPACITY_OUTCOME: 0,
    }
    failure_classes: dict[str, int] = {}
    #: Issue #763: the taxonomy catch-all rewrites a vocabulary miss into `other` and keeps the
    #: original in a bounded in-process ledger. Drain it per task so the coercion is measured
    #: rather than only logged.
    taxonomy_substitutions: list[dict[str, Any]] = []
    cycle_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    work_units = 0
    capacity_streak = 0
    _write_ai26_progress(counts, "ready")
    while work_units < work_limit and counts["claims"] < claim_limit:
        _write_ai26_progress(counts, "running_task")
        outcome = worker.run_once(reclaim_idle_ms=reclaim_idle_ms)
        counts["claims"] += 1
        counts[outcome] = counts.get(outcome, 0) + 1
        counts["quarantined"] += int(getattr(worker, "last_quarantined", 0))
        counts["resume_invalidated"] += int(getattr(worker, "last_resume_invalidated", 0))
        taxonomy_substitutions.extend(drain_taxonomy_substitutions())
        failure_class = getattr(worker, "last_failure_class", None)
        if failure_class:
            failure_classes[failure_class] = failure_classes.get(failure_class, 0) + 1
        _write_ai26_progress(counts, "task_finished")
        if getattr(worker, "last_provider_capacity_failure", False):
            capacity_streak += 1
        elif outcome not in ("duplicate", "idle"):
            capacity_streak = 0
        if capacity_streak >= (provider_abort_after or abort_after()):
            counts["provider_unavailable"] = 1
            logger.warning(
                "AI26 cycle parked: provider_unavailable reason=%s consecutive_failures=%d "
                "exit_code=%d (seed pass defers such tasks for %d min)",
                getattr(worker, "last_capacity_reason", "") or "provider_capacity",
                capacity_streak,
                EXIT_PROVIDER_UNAVAILABLE,
                backoff_minutes(),
            )
            break
        if outcome == "idle":
            break
        if outcome != "duplicate":
            work_units += 1
    # Expose the drain on the worker so the caller can persist it with the run's own identity; an
    # attribute rather than a third return value keeps every existing caller and test signature.
    worker.taxonomy_substitutions = taxonomy_substitutions
    worker.cycle_id = cycle_id
    counts["taxonomy_coerced"] = len(taxonomy_substitutions)
    _write_ai26_progress(counts, "cycle_finished")
    return counts, failure_classes


def _cycle_exit_status(
    *,
    attempted: int,
    completed: int,
    duplicate: int = 0,
    retry: int = 0,
    dead_letter: int = 0,
) -> int:
    """Compatibility helper used by regression tests for issue #101."""
    if attempted <= 0 or completed > 0 or duplicate == attempted:
        return 0
    if retry == 0 and dead_letter == 0:
        return 0
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one or more AI26 distributed analysis tasks")
    parser.add_argument("--run-manifest", required=True)
    parser.add_argument("--private-config", required=True)
    parser.add_argument("--codebook", required=True)
    parser.add_argument("--worker-id")
    parser.add_argument("--max-tasks", type=int, default=10)
    parser.add_argument(
        "--max-claims",
        type=int,
        default=None,
        help=(
            "Safety cap on queue entries examined in one cycle. "
            "--max-tasks counts non-duplicate work, not stale duplicate claims."
        ),
    )
    parser.add_argument("--reclaim-idle-ms", type=int, default=900_000)
    parser.add_argument(
        "--backfill-tasks",
        type=int,
        default=int(os.environ.get("LACLAUGPT_AI26_BACKFILL_TASKS", "3")),
        help=(
            "Slots of the cycle budget reserved for the oldest never-analysed documents (#429). "
            "0 restores the pure priority order, which never reaches the tail of the ready frame."
        ),
    )
    parser.add_argument(
        "--backfill-exclude-platforms",
        default=os.environ.get("LACLAUGPT_AI26_BACKFILL_EXCLUDE_PLATFORMS", ""),
        help=(
            "Comma-separated platforms the oldest-first backfill slice must skip (#433). "
            "Empty by default: nothing changes until a closed stratum is named here."
        ),
    )
    parser.add_argument("--seed-ready", action="store_true")
    parser.add_argument(
        "--rearm-failed",
        action="append",
        default=[],
        metavar="IDEMPOTENCY_KEY",
        help="Re-arm a terminally failed document so a later seed cycle may retry it.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    # The worker reports its per-cycle counts and diagnostics through the
    # ``laclaugpt_data_analysis`` logger. Without an installed handler those
    # INFO records fall back to ``logging.lastResort`` (WARNING) and are
    # dropped, so the cron log only ever showed warnings and the documented
    # LACLAUGPT_DEBUG=1 verbose mode was inert. Install the debug-mode
    # configuration first so the cycle summary reaches stderr (the cron log)
    # on every run, at INFO by default and DEBUG when requested.
    configure_logging()
    args = _parser().parse_args(argv)
    private_root = os.environ.get("LACLAUGPT_PRIVATE_CONFIG_DIR", "")
    if not private_root:
        raise SystemExit("LACLAUGPT_PRIVATE_CONFIG_DIR is required")
    settings = load_settings()
    binding = WorkerBinding.build(
        manifest_path=args.run_manifest,
        private_root=private_root,
        private_config=args.private_config,
        codebook=args.codebook,
        worker_id=args.worker_id,
    )
    worker, handoff = build_worker(binding, settings)
    for idempotency_key in args.rearm_failed:
        rearmed = worker.durable_store.rearm_terminal_failure(idempotency_key)
        logger.info("Re-armed terminal failure %s: records=%d", idempotency_key, rearmed)
    seeded = 0
    rejected_handoffs: list[dict[str, str]] = []
    seed_diagnostics: dict[str, int] = {}
    if args.seed_ready:
        seeded = seed_ready_tasks(
            binding,
            handoff,
            worker.queue,
            worker.durable_store,
            limit=max(args.max_tasks, 0),
            backfill_limit=max(args.backfill_tasks, 0),
            backfill_exclude_platforms=[
                name.strip()
                for name in str(args.backfill_exclude_platforms).split(",")
                if name.strip()
            ],
            fingerprint=worker.generation_fingerprint,
            rejected=rejected_handoffs,
            diagnostics=seed_diagnostics,
        )
        disposition = seed_disposition(seed_diagnostics)
        if disposition == SEED_UPSTREAM_EMPTY:
            # An idle analysis cycle and an empty upstream are the same log line
            # unless this is said out loud. Do not let a drained queue stand in
            # for a drained corpus.
            logger.warning(
                "AI26 seed found no ready handoff for run %s (examined=0 limit=%d): "
                "Collection handed over nothing. Confirm the frozen run id, project_id "
                "and Phase 1 date window before reading an idle cycle as a complete corpus.",
                binding.manifest.run_id,
                args.max_tasks,
            )
        else:
            logger.info(
                "AI26 seed disposition=%s run=%s %s",
                disposition,
                binding.manifest.run_id,
                seed_diagnostics,
            )
    counts, failure_classes = _run_bounded_cycle(
        worker,
        max_tasks=args.max_tasks,
        reclaim_idle_ms=args.reclaim_idle_ms,
        max_claims=args.max_claims,
        seeded=seeded,
    )
    if (
        seeded > 0
        and counts["completed"] == 0
        and counts.get("skipped", 0) == 0
        and counts["retry"] == 0
        and counts["dead-letter"] == 0
    ):
        logger.warning(
            "AI26 worker made no analysis progress despite %d newly seeded ready task(s); "
            "claims=%d duplicates=%d",
            seeded,
            counts["claims"],
            counts["duplicate"],
        )
    failures_collection = getattr(worker.durable_store, "failures", None)
    if counts.get("taxonomy_coerced") and failures_collection is not None:
        try:
            drift = summarise_and_write(
                failures_collection,
                worker.taxonomy_substitutions,
                project_id=binding.manifest.project_id,
                run_id=binding.manifest.run_id,
                codebook_revision=binding.manifest.codebook_sha256,
                cycle_id=worker.cycle_id,
            )
            if drift:
                # Warn rather than info: while this is non-zero, any distribution over these fields is
                # a mixture of genuine `other` and coerced near-misses (issue #763).
                logger.warning(
                    "AI26 taxonomy coercion: %d value(s) recorded as 'other' across %d distinct "
                    "value(s), codebook=%s cycle=%s; distributions over these fields are a mixture "
                    "until this rate is reported",
                    drift["total_coerced"],
                    drift["distinct_values"],
                    drift["codebook_revision"],
                    drift["cycle_id"],
                )
        except Exception as exc:  # a telemetry write must not fail the run, but must not be silent
            logger.warning("AI26 taxonomy telemetry unavailable: %s: %s", type(exc).__name__, exc)

    failure_summary = worker.durable_store.failure_summary()
    counts["handoff_rejected"] = len(rejected_handoffs)
    logger.info(
        "AI26 worker cycle: %s failure_classes=%s failure_summary=%s",
        counts,
        failure_classes,
        failure_summary,
    )
    if rejected_handoffs:
        logger.error(
            "AI26 handoff quarantine this cycle: %d ready handoff(s) could not be turned into "
            "tasks and were skipped, not deleted. First key: %s",
            len(rejected_handoffs),
            rejected_handoffs[0]["handoff_key"] or "<missing>",
        )
    return _cycle_exit_code(counts)
