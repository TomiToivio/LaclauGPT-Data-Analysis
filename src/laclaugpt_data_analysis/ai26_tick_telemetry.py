"""Append sanitized AI26 cron-tick outcomes to a private, queryable JSONL journal.

No credentials, source text, prompts, host paths or environment values are recorded.
An advisory lock prevents concurrent cron ticks from interleaving JSON writes.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .provider_capacity import CAPACITY_OUTCOME


def _classify_outcome(exit_code: int, stage: str, check_only: bool) -> str:
    """Name the tick outcome from the exit code and stage.

    #569: exit 75 means the provider said it had no capacity — neither a completed cycle nor a
    document failure, and an operator must be able to tell it from both. The order of the tests
    is the rule: provider capacity first, then an already-running lock, then a preflight refusal.
    """
    if exit_code == 75:
        return "provider_unavailable"
    if exit_code == 3:
        return "already_running"
    if exit_code != 0 and stage == "preflight":
        return "preflight_rejected"
    if check_only and exit_code == 0:
        return "check_ok"
    if exit_code == 0:
        return "cycle_completed"
    return "cycle_failed"


def _add_cycle_timing(event: dict, cycle_started: str) -> None:
    """Add the cycle's runtime to the event when a worker actually began (#862 item 3).

    A cycle's runtime is a query, not an inference: skipped ticks carry no cycle_started and
    therefore no elapsed. A malformed stamp is recorded as malformed and never fails a cycle.
    """
    if not cycle_started:
        return
    try:
        started = datetime.fromisoformat(cycle_started)
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        finished = datetime.now(timezone.utc)
        event["cycle_started_utc"] = started.astimezone(timezone.utc).isoformat()
        event["cycle_finished_utc"] = finished.isoformat()
        event["cycle_elapsed_seconds"] = max(0, round((finished - started).total_seconds(), 1))
    except (ValueError, TypeError):
        # Never fail a cycle because a start stamp was malformed; the journal keeps
        # the outcome and the malformed value is not propagated.
        event["cycle_started_utc"] = None
        event["cycle_finished_utc"] = None
        event["cycle_elapsed_seconds"] = None
        event["cycle_started_malformed"] = True


def _read_progress_units(progress_path: Path | None, stage: str, event: dict) -> int:
    """Units of work the checkpoint shows, and the lock-stage progress fields.

    `completed + duplicate` is the cycle's throughput (#101): a cycle that persisted or
    recognised work is progressing even when one task retried and the worker exited 1; reading
    exit 1 as "no progress" would alarm on ordinary retries and hide a real stall in the noise.
    A checkpoint is only evidence of the last completed boundary, not proof that the current
    model call is hung or healthy.
    """
    progress_units = 0
    if progress_path is None:
        return progress_units
    try:
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        progress_units = int(progress.get("completed", 0)) + int(progress.get("duplicate", 0))
        if stage == "lock":
            observed = datetime.fromisoformat(progress["timestamp_utc"])
            if observed.tzinfo is None:
                raise ValueError("progress timestamp missing timezone")
            event["progress_age_seconds"] = max(
                0, int((datetime.now(timezone.utc) - observed).total_seconds())
            )
            event["progress_phase"] = str(progress.get("phase", ""))[:32]
            event["progress_claims"] = int(progress.get("claims", 0))
            event["progress_completed"] = int(progress.get("completed", 0))
            event["progress_retry"] = int(progress.get("retry", 0))
    except (OSError, ValueError, TypeError, KeyError):
        if stage == "lock":
            event["progress_phase"] = "unavailable"
    return progress_units


def _summarize_streaks(
    previous, outcome: str, event: dict, *, stage: str, progress_units: int
) -> None:
    """Count trailing skip/reject streaks, the stall streak and the last success.

    Trailing runs are counted *independently* (#554): breaking the loop as soon as the reason
    changed let a pipeline that alternated already_running (the flock held by an orphan) with
    preflight_rejected (a stale checkout) never reach either threshold, so a locked pipeline
    suppressed the alarm about the very reason it was locked. A stall is "no successful cycle",
    whatever the reason; a manual check_ok neither advances nor resets a run; a cycle that moved
    work is progress even if the worker exited 1 for one retried task.
    """
    trailing_skip = trailing_reject = 0
    in_skip = in_reject = True
    stall_streak = 0
    stall_reasons: dict[str, int] = {}
    last_success = ""
    for raw in reversed(previous):
        try:
            prior = json.loads(raw)
        except ValueError:
            continue
        state = prior.get("outcome")
        if state == "check_ok":
            continue
        if state == "cycle_completed":
            last_success = str(prior.get("timestamp_utc") or "")
            break
        if state == "already_running" and in_skip:
            trailing_skip += 1
        else:
            in_skip = False
        if state == "preflight_rejected" and in_reject:
            trailing_reject += 1
        else:
            in_reject = False
        stall_streak += 1
        if state in (
            "already_running",
            "preflight_rejected",
            "cycle_failed",
            CAPACITY_OUTCOME,
        ):
            stall_reasons[str(state)] = stall_reasons.get(str(state), 0) + 1
    if outcome == "cycle_completed":
        # The success that ends a stall must read as zero on its own event, and it is
        # the most recent success for anyone reading `last_success_utc`.
        stall_streak = 0
        stall_reasons = {}
        last_success = str(event["timestamp_utc"])
    elif outcome in (
        "already_running",
        "preflight_rejected",
        "cycle_failed",
        CAPACITY_OUTCOME,
    ):
        if stage == "complete" and progress_units > 0:
            stall_streak = 0
            stall_reasons = {}
            last_success = str(event["timestamp_utc"])
        else:
            stall_streak += 1
            stall_reasons[outcome] = stall_reasons.get(outcome, 0) + 1
    event["skip_streak"] = trailing_skip + 1 if outcome == "already_running" else 0
    event["reject_streak"] = trailing_reject + 1 if outcome == "preflight_rejected" else 0
    event["stall_streak"] = stall_streak
    event["stall_reasons"] = dict(sorted(stall_reasons.items()))
    event["last_success_utc"] = last_success or None


def _escalation(
    event: dict, *, stall_threshold: int, skip_threshold: int, reject_threshold: int
) -> str | None:
    """One ladder, in one order: stalled > skipped > rejected (#561-#563).

    The single-reason names stay for homogeneous streaks, because an operator recognises them;
    a mixed run reaches `stalled` through `stall_streak`.
    """
    if stall_threshold and event["stall_streak"] >= stall_threshold:
        return "stalled"
    if skip_threshold and event["skip_streak"] >= skip_threshold:
        return "skipped"
    if reject_threshold and event["reject_streak"] >= reject_threshold:
        return "rejected"
    return None


def _announce_escalation(event: dict) -> None:
    """Operator line on stderr (#514) naming the reason mix and the last success (#554)."""
    reasons = ",".join(f"{name}x{count}" for name, count in event["stall_reasons"].items())
    print(
        f"ALERT: AI26 analysis is not completing ({event['escalation']}): "
        f"stall_streak={event['stall_streak']} reasons={reasons or 'none'} "
        f"last_success={event['last_success_utc'] or 'never in journal'} "
        f"skip_streak={event['skip_streak']} reject_streak={event['reject_streak']}",
        file=sys.stderr,
    )


def _write_alert_status(path: Path, event: dict) -> None:
    """A stable, private status file a host-side watcher can poll.

    Alarm delivery itself remains an operator choice, not an invented route.
    """
    status_path = path.with_name("ai26-analysis-alert.json")
    temporary = status_path.with_name(status_path.name + "." + str(os.getpid()) + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as status:
            os.chmod(temporary, 0o600)
            json.dump(
                {
                    k: event[k]
                    for k in (
                        "timestamp_utc",
                        "outcome",
                        "skip_streak",
                        "reject_streak",
                        "stall_streak",
                        "stall_reasons",
                        "last_success_utc",
                        "escalation",
                    )
                },
                status,
            )
            status.write("\n")
        os.replace(temporary, status_path)
    finally:
        if temporary.exists():
            temporary.unlink()


def append_tick(
    path: Path,
    *,
    stage: str,
    exit_code: int,
    check_only: bool,
    worker_status: str = "",
    report_status: str = "",
    git_sha: str = "",
    skip_threshold: int = 0,
    reject_threshold: int = 0,
    stall_threshold: int = 0,
    progress_path: Path | None = None,
    cycle_started: str = "",
) -> dict:
    """Write exactly one atomic JSONL event per invocation, including skipped ticks."""
    outcome = _classify_outcome(exit_code, stage, check_only)
    event = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "outcome": outcome,
        "stage": stage,
        "exit_code": exit_code,
        "check_only": check_only,
        "worker_status": worker_status or None,
        "report_status": report_status or None,
        "git_sha": git_sha or None,
    }
    _add_cycle_timing(event, cycle_started)
    progress_units = _read_progress_units(progress_path, stage, event)
    if skip_threshold < 0 or reject_threshold < 0:
        raise ValueError("thresholds must be >= 0 (zero disables escalation)")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # A single O_APPEND write under flock; do not replace a shared inode.
    fd = os.open(path, os.O_CREAT | os.O_APPEND | os.O_RDWR, 0o600)
    try:
        with os.fdopen(fd, "a+", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.seek(0)
            previous = deque(stream, maxlen=100)
            _summarize_streaks(previous, outcome, event, stage=stage, progress_units=progress_units)
            event["escalation"] = _escalation(
                event,
                stall_threshold=stall_threshold,
                skip_threshold=skip_threshold,
                reject_threshold=reject_threshold,
            )
            if event["escalation"]:
                _announce_escalation(event)
            stream.seek(0, os.SEEK_END)
            stream.write(json.dumps(event, separators=(",", ":"), sort_keys=True) + "\n")
            stream.flush()
            _write_alert_status(path, event)
            fcntl.flock(stream, fcntl.LOCK_UN)
    finally:
        # fdopen owns the descriptor after success; do not double-close.
        pass
    return event


def main() -> None:
    """CLI entry-point to record a sanitized AI26 cron tick outcome."""
    parser = argparse.ArgumentParser(
        description="Record sanitized AI26 cron outcome in private JSONL"
    )
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument(
        "--stage", required=True, choices=("preflight", "check", "lock", "worker", "complete")
    )
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--worker-status", default="")
    parser.add_argument("--report-status", default="")
    parser.add_argument("--git-sha", default="")
    parser.add_argument("--progress-path", type=Path, default=None)
    parser.add_argument("--skip-threshold", type=int, default=0)
    parser.add_argument("--reject-threshold", type=int, default=0)
    parser.add_argument(
        "--stall-threshold",
        type=int,
        default=0,
        help="alert when this many consecutive ticks complete no cycle, whatever the reason",
    )
    parser.add_argument(
        "--cycle-started",
        default="",
        help="ISO-8601 timestamp of when the worker cycle began (#862 item 3); skipped ticks omit it",
    )
    args = parser.parse_args()
    append_tick(
        args.path,
        stage=args.stage,
        exit_code=args.exit_code,
        check_only=args.check_only,
        worker_status=args.worker_status,
        report_status=args.report_status,
        git_sha=args.git_sha,
        skip_threshold=args.skip_threshold,
        reject_threshold=args.reject_threshold,
        stall_threshold=args.stall_threshold,
        progress_path=args.progress_path,
        cycle_started=args.cycle_started,
    )


if __name__ == "__main__":
    main()
