"""Issue #784: a tick that arrives while a cycle still holds the lock is a SKIP, not a
deployment failure.

Measured 2026-12-09 18:05:07 EET: the 17:05 cycle was still running (durations today 62-89 min
against a 60 min period), so `deploy_update` correctly declined to fast-forward the checkout.
The strict drift gate runs before the flock is taken, so the tick aborted with
`ERROR: Analysis checkout failed deployment verification ...` while the checkout was clean and
0 ahead / 9 behind. An ordinary overrun was therefore reported as a broken deployment, and the
tick was lost twice: once because a cycle was running and again because the gate refused.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_ai26_laskin.sh"

PROBE = "if (( ! CHECK_ONLY )); then"


def _script() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_held_lock_is_probed_before_any_deployment_gate():
    script = _script()
    assert PROBE in script
    probe = script.index(PROBE)
    assert script.index("lock_is_free() {") < probe, "the probe must follow the helper definition"
    assert probe < script.index("deploy_update --path"), (
        "deploy_update must not run under a held lock"
    )
    assert probe < script.index("deploy_drift --strict"), (
        "the strict gate must not decide a held lock"
    )


def test_held_lock_reports_already_running_and_exits_three():
    script = _script()
    branch = script[script.index(PROBE) :].split("\nfi\n", 1)[0]
    assert "status=already_running" in branch
    assert "exit 3" in branch
    # #865: a skip must name the holder, or it cannot be distinguished from a stall.
    assert "lock_holder_fields" in branch
    assert "exit 0" not in branch


def test_check_only_still_verifies_deployment():
    script = _script()
    branch_start = script.index(PROBE)
    guard = script[branch_start : branch_start + 200]
    assert "! CHECK_ONLY" in guard
