"""Fast-forward a deployed checkout when that is provably safe (#564, #674).

The AI26 runner used to reject every cycle whose checkout was not exactly at
``origin/main``. On a repository where several agents push to ``main``, a checkout is
behind within the hour, so ordinary drift became a full stall: two rejected cycles, an
alert, and no analysis until somebody fast-forwarded between cron slots (#554 made the
stall loud; it did not give the runner a way to clear it).

Option 2 from that issue — run the older tree and record it — contradicts the rule this
deployment is built on: the checkout *is* the runtime, and merged fixes are not in effect
until it is refreshed. So this module does the human's ``git merge --ff-only origin/main``
deterministically, and only when nothing can be lost.

#674 added the case that actually stalled the worker: the checkout sat on a leftover branch
(``feat/653-studyd-definition-bridge``) whose ``HEAD`` was a *strict ancestor* of
``origin/main``. That branch carries no commits of its own — switching to ``main`` discards
nothing — yet the first version refused on the branch name alone, and the tick never ran.
A detached ``HEAD`` at such a commit is the same situation, and it is the usual shape of a
deployed checkout.

So the rule is about content, not labels:

* the working tree is clean;
* ``HEAD`` has nothing that ``origin/<expected>`` lacks (nothing ahead);
* no run holds the wrapper's lock (a live cycle must not have files changed under it).

Given those, a stale ``main`` is fast-forwarded, and a leftover branch or detached ``HEAD``
is *adopted*: moved onto the expected branch and fast-forwarded. A branch with commits of
its own is somebody's work and is still refused, with the reason naming it.

Anything refused is refused with a reason, and the caller's strict deployment gate reports
it. A refusal here is never silent: the reason is printed and returned.
"""

from __future__ import annotations

import argparse
import fcntl
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

__all__ = ["UpdateDecision", "fast_forward_checkout"]

#: Reasons, in the order they are checked.
CURRENT = "current"
UPDATED = "fast-forwarded"
ADOPTED = "switched-to-branch"  # leftover branch, or detached HEAD, moved onto the expected branch
DIRTY = "dirty-tree"
AHEAD = "commits-ahead"
WRONG_BRANCH = "wrong-branch"  # a branch with its own commits: refused, never adopted
LOCKED = "lock-held"
NOT_A_REPO = "not-a-git-checkout"
FF_FAILED = "fast-forward-failed"
SWITCH_FAILED = "switch-failed"

#: What ``git rev-parse --abbrev-ref HEAD`` prints on a detached HEAD.
DETACHED = "HEAD"


@dataclass(frozen=True)
class UpdateDecision:
    """What was decided, and why. ``reason`` is stable enough to log and to test."""

    reason: str
    updated: bool
    before: str
    after: str
    behind: int = 0
    ahead: int = 0
    #: The branch left behind by an adoption, so the log says what the checkout was on.
    previous_branch: str = ""

    @property
    def ok(self) -> bool:
        return self.reason in (CURRENT, UPDATED, ADOPTED)

    def describe(self) -> str:
        detail = f"head={self.before}"
        if self.updated:
            detail = f"{self.before}->{self.after}"
        counts = f" behind={self.behind} ahead={self.ahead}" if self.behind or self.ahead else ""
        was = f" from={self.previous_branch}" if self.previous_branch else ""
        return f"checkout {self.reason}{counts}{was} {detail}"


def _git(path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _rev(path: Path, ref: str) -> str:
    result = _git(path, "rev-parse", "--short", ref)
    return result.stdout.strip() if result.returncode == 0 else ""


def _lock_is_held(lock_file: Path | None) -> bool:
    """True when another process holds the wrapper's flock."""
    if lock_file is None:
        return False
    if not lock_file.exists():
        return False
    try:
        with lock_file.open("a+") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(handle, fcntl.LOCK_UN)
    except OSError:
        # An unreadable lock file must not be read as "free": refuse the update instead.
        return True
    return False


def _switch_to(path: Path, branch: str, remote_ref: str) -> subprocess.CompletedProcess[str]:
    """Move onto ``branch``, creating it from the compared remote ref when there is no local one.

    ``--no-guess`` matters: git's DWIM guess will happily create ``main`` from *another*
    remote's branch, and the whole point is to land on exactly the ref that was compared.
    """
    if _git(path, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0:
        return _git(path, "switch", "--quiet", branch)
    return _git(path, "switch", "--quiet", "--create", branch, "--track", remote_ref, "--no-guess")


def fast_forward_checkout(
    path: str | Path,
    *,
    expected_branch: str = "main",
    lock_file: str | Path | None = None,
    fetch: bool = True,
) -> UpdateDecision:
    """Move ``path`` onto ``origin/<expected_branch>`` if nothing can be lost."""
    root = Path(path)
    if _git(root, "rev-parse", "--git-dir").returncode != 0:
        return UpdateDecision(NOT_A_REPO, False, "", "")

    before = _rev(root, "HEAD")
    branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    on_expected = branch == expected_branch

    # The tree is checked before anything else touches it: a dirty tree is the one state where a
    # switch could carry uncommitted work onto another branch. Untracked paths are not uncommitted
    # work in that sense: a stray .bak or scratch directory in the checkout must not hold the
    # deployment back (2027-01-02: two untracked paths blocked the Laskin hourly cycle as
    # preflight_rejected while the checkout was four commits behind). A merge that would overwrite
    # an untracked path still fails at the ff step (FF_FAILED) and leaves the file alone.
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        return UpdateDecision(DIRTY, False, before, "")

    if fetch:
        # Best effort: a cron host without network still gets the last known origin/main,
        # which is what the strict gate would have compared against anyway.
        _git(root, "fetch", "--quiet", "origin", expected_branch)

    remote_ref = f"origin/{expected_branch}"
    if _rev(root, remote_ref) == "":
        return UpdateDecision(NOT_A_REPO, False, before, "")

    counts = _git(root, "rev-list", "--left-right", "--count", f"HEAD...{remote_ref}")
    if counts.returncode != 0:
        return UpdateDecision(NOT_A_REPO, False, before, "")
    # `--left-right` prints the left side first: commits only in HEAD (ahead), then commits
    # only in the remote (behind).
    ahead_text, _, behind_text = counts.stdout.strip().partition("\t")
    ahead = int(ahead_text or 0)
    behind = int(behind_text or 0)

    if ahead:
        # Commits exist only here. On the expected branch that is unpushed work; on any other
        # branch it is that branch's reason to exist. Either way it is not ours to discard.
        if on_expected:
            return UpdateDecision(AHEAD, False, before, before, behind, ahead)
        return UpdateDecision(WRONG_BRANCH, False, before, before, behind, ahead, branch)

    if on_expected and behind == 0:
        return UpdateDecision(CURRENT, False, before, before, behind, ahead)

    if _lock_is_held(Path(lock_file) if lock_file else None):
        # A running cycle must not have the tree changed under it; the next tick will see
        # the same drift and update once the lock is free.
        return UpdateDecision(LOCKED, False, before, before, behind, ahead)

    if not on_expected:
        switched = _switch_to(root, expected_branch, remote_ref)
        if switched.returncode != 0:
            tail = (switched.stderr or switched.stdout).strip().splitlines()[-1:] or [""]
            return UpdateDecision(
                f"{SWITCH_FAILED}: {tail[0]}", False, before, before, behind, ahead
            )

    if behind:
        merged = _git(root, "merge", "--ff-only", remote_ref)
        if merged.returncode != 0:
            tail = (merged.stderr or merged.stdout).strip().splitlines()[-1:] or [""]
            return UpdateDecision(f"{FF_FAILED}: {tail[0]}", False, before, before, behind, ahead)

    after = _rev(root, "HEAD")
    expected = _rev(root, remote_ref)
    if after != expected:
        # Verify rather than trust: an update that does not land on the compared ref has not done
        # what this function claims, and the gate must not be told otherwise.
        return UpdateDecision(
            f"{FF_FAILED}: head {after} does not match {remote_ref} {expected}",
            False,
            before,
            after,
            behind,
            ahead,
        )

    if on_expected:
        return UpdateDecision(UPDATED, True, before, after, behind, ahead)
    return UpdateDecision(ADOPTED, True, before, after, behind, ahead, branch)


def main(argv: list[str] | None = None) -> int:
    """Apply incremental deployment updates to a live study checkout."""
    parser = argparse.ArgumentParser(
        description="Fast-forward the AI26 analysis checkout when that is provably safe (#564, #674)"
    )
    parser.add_argument("--path", required=True, type=Path)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--lock-file", type=Path, default=None)
    parser.add_argument("--no-fetch", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    decision = fast_forward_checkout(
        args.path,
        expected_branch=args.branch,
        lock_file=args.lock_file,
        fetch=not args.no_fetch,
    )
    if not args.quiet:
        stream = sys.stdout if decision.ok else sys.stderr
        print(f"AI26 checkout update: {decision.describe()}", file=stream)
    # The caller's strict drift gate owns the pass/fail decision. This command only
    # performs a safe update and reports what it did; refusing here is not an error.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
