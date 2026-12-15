"""Scope of the numbered EP24 pipeline: which stages exist and which are active (#380).

All nine analysis/export stages are active by default and Stage 0 is the bootstrap. The older paused-stage
environment switch is accepted as a harmless compatibility input and no longer pauses anything, which is why
``paused_included()`` answers ``True`` unconditionally: a caller that still reads the variable must not read it
as a permission it once had.

Pure on purpose — no environment read, no import of a storage driver, no side effects at import time — so a
test can pin the numbering without a database.

Source: TomiToivio/LaclauGPT-Multimodal-Analysis at 7655b88db000a43a4a18e72494dc0ee9c55c454a (CC0 1.0
Universal); see docs/LEGACY_HARVEST_382.md.
"""

from __future__ import annotations

ACTIVE_STEPS: tuple[int, ...] = tuple(range(10))
PAUSED_STEPS: tuple[int, ...] = ()
INCLUDE_PAUSED_ENV = "EP24_INCLUDE_PAUSED_STEPS"


def paused_included() -> bool:
    """All formerly paused stages are now part of normal operation."""
    return True


def is_paused(step: int) -> bool:
    return step in PAUSED_STEPS


def default_last_step() -> int:
    return max(ACTIVE_STEPS)


def allows(step: int) -> bool:
    return step in ACTIVE_STEPS


def guard(step: int) -> None:
    if not allows(step):
        raise ValueError(f"Unknown EP24 step {step}; expected 0..9")


def scope_label(step: int) -> str:
    return "active" if allows(step) else "unknown"
