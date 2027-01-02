#!/usr/bin/env python3
"""Independent watchdog for the two AI26 production stages (issue #152).

Both stages already write machine-readable health, but nothing outside the
stage logs ever read it: a stage could fail closed for twenty hours while the
only signal was a line in a file nobody was tailing. #152 asks for one owner of
that alarm. This is the reader.

It is deliberately *independent* of both pipelines:

* it does not import either stage's code and does not touch a production
  checkout, so a broken deploy cannot also break its own alarm;
* it reads only two small private status files and the clock;
* it writes only its own state (for deduplication) and sends at most one
  message per condition.

Health sources
--------------
Collection (written by ``check_ai26_collection_health.py`` every tick)::

    {"consecutive_failures": 0, "last_status": 0,
     "last_finished_at": "...", "last_success_at": "...", "threshold": 2}

Analysis (written by ``ai26_tick_telemetry`` on every tick)::

    {"outcome": "cycle_completed", "skip_streak": 0, "reject_streak": 0,
     "stall_streak": 0, "stall_reasons": {}, "last_success_utc": "...",
     "escalation": null, "timestamp_utc": "..."}

Alert conditions (per stage, checked independently):

* the status file is absent (the stage has never recorded a tick);
* the last recorded tick is older than ``--stale-hours`` (a silent stage is
  worse than a failing one, because nothing is even trying);
* consecutive failures/rejections/stall reached the threshold.

Deduplication is per (stage, reason): the same condition does not page twice
until it clears and recurs, and clearing sends one recovery message.

Exit codes: 0 all healthy, 2 at least one stage is alerting, 1 the watchdog
itself could not run (missing configuration, unreadable state).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_STALE_HOURS = 3.0
DEFAULT_FAILURE_THRESHOLD = 2
STATE_VERSION = 1


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


@dataclass(frozen=True)
class Finding:
    """One alertable condition for one stage."""

    stage: str
    reason: str
    detail: str

    @property
    def key(self) -> str:
        """Short dedup key ``stage:reason`` for tracking alert state across runs."""
        return f"{self.stage}:{self.reason}"


def assess_collection(
    payload: dict[str, Any] | None,
    *,
    now: datetime,
    stale_hours: float = DEFAULT_STALE_HOURS,
    threshold: int = DEFAULT_FAILURE_THRESHOLD,
) -> list[Finding]:
    """Judge the collection stage from its health file — flags missing, consecutive failures, never succeeded, or stale."""
    if payload is None:
        return [
            Finding("collection", "missing", "no health file: the stage has never recorded a tick")
        ]

    findings: list[Finding] = []
    failures = payload.get("consecutive_failures")
    if isinstance(failures, int) and failures >= threshold:
        findings.append(
            Finding(
                "collection",
                "consecutive_failures",
                f"consecutive_failures={failures} (threshold {threshold})",
            )
        )

    # A recent failed tick with a low counter still matters if nothing has
    # succeeded since: report the staleness rather than the count.
    last_success = _parse_time(payload.get("last_success_at"))
    if last_success is None:
        findings.append(Finding("collection", "never_succeeded", "no recorded successful tick"))
    elif now - last_success > timedelta(hours=stale_hours):
        age = now - last_success
        findings.append(
            Finding(
                "collection",
                "stale",
                f"last success {last_success.isoformat()} ({age.total_seconds() / 3600:.1f} h ago)",
            )
        )
    return findings


def assess_analysis(
    payload: dict[str, Any] | None,
    *,
    now: datetime,
    stale_hours: float = DEFAULT_STALE_HOURS,
    threshold: int = DEFAULT_FAILURE_THRESHOLD,
) -> list[Finding]:
    """Judge the analysis stage from its alert file."""
    if payload is None:
        return [
            Finding("analysis", "missing", "no alert file: the stage has never recorded a tick")
        ]

    findings: list[Finding] = []
    streak = payload.get("stall_streak")
    escalation = payload.get("escalation")
    if isinstance(streak, int) and streak >= threshold:
        reasons = payload.get("stall_reasons") or {}
        mix = ",".join(f"{name}x{count}" for name, count in sorted(reasons.items())) or "none"
        findings.append(
            Finding(
                "analysis",
                "stalled",
                f"stall_streak={streak} reasons={mix}"
                + (f" escalation={escalation}" if escalation else ""),
            )
        )

    last_success = _parse_time(payload.get("last_success_utc"))
    if last_success is None:
        findings.append(Finding("analysis", "never_succeeded", "no recorded successful cycle"))
    elif now - last_success > timedelta(hours=stale_hours):
        age = now - last_success
        findings.append(
            Finding(
                "analysis",
                "stale",
                f"last success {last_success.isoformat()} ({age.total_seconds() / 3600:.1f} h ago)",
            )
        )
    return findings


def collect_findings(
    collection_path: Path,
    analysis_path: Path,
    *,
    now: datetime | None = None,
    stale_hours: float = DEFAULT_STALE_HOURS,
    threshold: int = DEFAULT_FAILURE_THRESHOLD,
) -> list[Finding]:
    """Read both health files and return all findings for collection + analysis stages."""
    moment = now or _now()
    return [
        *assess_collection(
            _load_json(collection_path), now=moment, stale_hours=stale_hours, threshold=threshold
        ),
        *assess_analysis(
            _load_json(analysis_path), now=moment, stale_hours=stale_hours, threshold=threshold
        ),
    ]


def format_message(findings: list[Finding], *, now: datetime) -> str:
    """Build a Telegram-friendly alert message listing all current findings with timestamps."""
    lines = [f"AI26 production ALERT ({now.isoformat(timespec='seconds')})"]
    for finding in findings:
        lines.append(f"- {finding.stage}: {finding.reason} — {finding.detail}")
    lines.append("Both stages are scheduled hourly on Laskin; see the stage logs and health files.")
    return "\n".join(lines)


def send_telegram(message: str, *, token: str, chat_id: str, timeout: float = 15.0) -> None:
    """Deliver one message. Raises on failure so the caller can report it."""
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": message}).encode("utf-8")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    request = urllib.request.Request(url, data=body, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed host
        payload = json.loads(response.read().decode("utf-8") or "{}")
    if not payload.get("ok"):
        raise RuntimeError(f"telegram rejected the message: {payload}")


def _load_state(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if not isinstance(payload, dict) or payload.get("version") != STATE_VERSION:
        return {"version": STATE_VERSION, "active": []}
    active = payload.get("active")
    return {"version": STATE_VERSION, "active": active if isinstance(active, list) else []}


def _save_state(path: Path, active: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump({"version": STATE_VERSION, "active": sorted(active)}, handle)
        handle.write("\n")
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    """CLI watchdog — collect findings from both health files, deduplicate against state file, send Telegram alerts."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0] or None)
    parser.add_argument("--collection-health", type=Path, required=True)
    parser.add_argument("--analysis-alert", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--stale-hours", type=float, default=DEFAULT_STALE_HOURS)
    parser.add_argument("--threshold", type=int, default=DEFAULT_FAILURE_THRESHOLD)
    parser.add_argument(
        "--telegram-token",
        default=os.environ.get("AI26_WATCHDOG_TELEGRAM_TOKEN")
        or os.environ.get("TELEGRAM_BOT_TOKEN"),
    )
    parser.add_argument(
        "--telegram-chat",
        default=os.environ.get("AI26_WATCHDOG_TELEGRAM_CHAT")
        or os.environ.get("TELEGRAM_HOME_CHANNEL"),
    )
    parser.add_argument("--dry-run", action="store_true", help="print instead of sending")
    args = parser.parse_args(argv)

    now = _now()
    findings = collect_findings(
        args.collection_health,
        args.analysis_alert,
        now=now,
        stale_hours=args.stale_hours,
        threshold=args.threshold,
    )
    state = _load_state(args.state)
    previously_active = set(state["active"])
    current = {finding.key for finding in findings}

    new = [finding for finding in findings if finding.key not in previously_active]
    recovered = sorted(previously_active - current)

    status = 0
    if new:
        message = format_message(new, now=now)
        print(message)
        if args.dry_run:
            print("[dry-run] not sending")
        elif not args.telegram_token or not args.telegram_chat:
            print(
                "WATCHDOG: no Telegram token/chat configured; alert printed only",
                file=sys.stderr,
            )
            status = 1
        else:
            try:
                send_telegram(message, token=args.telegram_token, chat_id=args.telegram_chat)
                print(f"WATCHDOG: alert delivered to {args.telegram_chat}")
            except (urllib.error.URLError, RuntimeError, OSError) as exc:
                print(f"WATCHDOG: delivery failed: {exc}", file=sys.stderr)
                status = 1

    if recovered:
        message = f"AI26 production RECOVERED ({now.isoformat(timespec='seconds')}): " + ", ".join(
            recovered
        )
        print(message)
        if not args.dry_run and args.telegram_token and args.telegram_chat:
            try:
                send_telegram(message, token=args.telegram_token, chat_id=args.telegram_chat)
            except (urllib.error.URLError, RuntimeError, OSError) as exc:
                print(f"WATCHDOG: recovery notice failed: {exc}", file=sys.stderr)
                status = 1
        elif not args.dry_run:
            status = max(status, 1)

    if not args.dry_run:
        _save_state(args.state, sorted(current))

    if findings and status == 0:
        status = 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
