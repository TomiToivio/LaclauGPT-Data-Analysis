"""#865: the wrapper's lock probe must have three states and a skip must name its holder.

These tests execute the real helper block extracted from ``scripts/run_ai26_laskin.sh`` — not a copy of it — so
the assertions cannot drift from the deployed code. Three states are pinned because the old boolean reported an
unopenable lock file as contention, which made an I/O fault look like a running cycle.
"""

from __future__ import annotations

import fcntl
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_ai26_laskin.sh"

START = "# >>> lock helpers (#865)"
END = "# <<< lock helpers (#865)"


def _helpers() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    assert START in text and END in text, "lock helper markers are the extraction contract"
    return text[text.index(START) : text.index(END)]


def _run(lock_file: Path, pid_line: str | None = None) -> str:
    if pid_line is not None:
        Path(f"{lock_file}.pid").write_text(pid_line + "\n", encoding="utf-8")
    harness = f"""set -uo pipefail
LOCK_FILE={str(lock_file)!r}
LOCK_PID_FILE="${{LOCK_FILE}}.pid"
{_helpers()}
if lock_is_free; then
  echo "state=free code=0"
else
  echo "state=blocked code=$LOCK_PROBE_STATUS"
fi
echo "fields: $(lock_holder_fields)"
"""
    out = subprocess.run(
        ["bash", "-c", harness], capture_output=True, text=True, timeout=30, check=False
    )
    assert out.returncode == 0, out.stderr
    return out.stdout


def test_free_lock_reports_state_zero(tmp_path):
    lock = tmp_path / "analysis.lock"
    out = _run(lock)
    assert "state=free code=0" in out
    assert "pid_file=absent" in out
    assert "holder_wrapper=none" in out


def test_held_lock_reports_state_one(tmp_path):
    lock = tmp_path / "analysis.lock"
    with open(lock, "w", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        out = _run(lock)
        assert "state=blocked code=1" in out, out


def test_unopenable_lock_file_is_its_own_state(tmp_path):
    """A permission fault on the lock file must never be reported as contention."""
    locked_dir = tmp_path / "run"
    locked_dir.mkdir()
    lock = locked_dir / "analysis.lock"
    locked_dir.chmod(0o500)
    try:
        out = _run(lock)
        assert "state=blocked code=2" in out, out
    finally:
        locked_dir.chmod(0o700)


def test_holder_fields_name_live_and_dead_pids(tmp_path):
    lock = tmp_path / "analysis.lock"
    lock.touch()
    dead = 4194303  # above any plausible live pid on this host
    out = _run(lock, pid_line=f"{os.getpid()} {dead}")
    assert "holder_worker=%d alive=yes" % os.getpid() in out
    assert f"holder_wrapper={dead} alive=no" in out
    assert "pid_file=present" in out


def test_malformed_pid_file_is_reported_not_fatal(tmp_path):
    lock = tmp_path / "analysis.lock"
    lock.touch()
    out = _run(lock, pid_line="not-a-pid")
    assert "pid_file=present" in out
    assert "state=free" in out or "state=blocked" in out  # must not raise under set -u


def test_both_skip_sites_name_the_site_and_the_holder():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "site=prelock" in text
    assert "site=flock" in text
    assert text.count("lock_holder_fields") >= 3  # definition plus both skip sites
    assert "status=lock_error exit_code=5" in text
    assert "reason=cannot_open_lock_file" in text


@pytest.mark.parametrize("phrase", ["fuser -v", "exit 5"])
def test_recurrence_is_actionable(phrase):
    """The issue asks that a recurrence name a live holder or show a phantom; both need the hint in the log."""
    assert phrase in SCRIPT.read_text(encoding="utf-8")
