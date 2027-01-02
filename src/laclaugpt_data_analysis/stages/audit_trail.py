"""Preserve stage attempts and distinguish failed plugins from disabled ones."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..canonical import CanonicalRecord


def record_plugin_failure(record: CanonicalRecord, name: str, exc: BaseException) -> None:
    """Record an optional method's failure without blocking the canonical core (#949, #380).

    Only the exception class is stored. The message is deliberately not kept or logged: exception
    strings routinely carry the source span being analysed, and a private corpus does not become
    publishable because the text arrived inside a traceback (#515). The class name is enough to
    tell an operator what broke without duplicating corpus content into a second store.

    A failure is recorded, never silently swallowed: `analysis.plugin_failures` is part of the
    output, so a run that lost an extension is distinguishable from one that never asked for it.
    """
    record.analysis.plugin_failures[name] = {
        "error": type(exc).__name__,
        "required": False,
    }


def append_stage(record: CanonicalRecord, name: str, payload: dict[str, Any]) -> None:
    """Append one entry to the record's stage audit trail.

    The trail is append-only per stage: re-running a stage records a second
    entry rather than overwriting the first, so a retry stays visible.
    """
    existing = record.intermediate.stage_outputs.get(name)
    if isinstance(existing, list):
        history = existing
    elif existing is None:
        history = []
    else:
        # Older records may store one payload instead of a list of attempts.
        history = [existing]
    history.append(payload)
    record.intermediate.stage_outputs[name] = history


def now_iso() -> str:
    """UTC timestamp used for stage records."""
    return datetime.now(UTC).isoformat()
