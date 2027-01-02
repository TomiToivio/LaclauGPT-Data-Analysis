"""Small helpers shared by the CSC Roihu study runners.

The EP24, Hungary26 and Hungary26 Phase 2 runners each carried their own copy of
``stable_json``, ``sha256_text`` and ``_git_sha``. They live here so the JSON
serialisation, the hex digest and the git revision lookup cannot drift between
runners; behaviour is identical to the copies they replace.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


def stable_json(value: Any) -> str:
    """Serialise a value deterministically: sorted keys, UTF-8, compact separators."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256_text(value: str) -> str:
    """Return the hex SHA-256 of a UTF-8 string."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def git_sha(path: Path) -> str:
    """Return the git HEAD SHA of a checkout, or ``"unknown"`` when it cannot be read."""
    try:
        return subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except Exception:
        return "unknown"
