"""Shared file helpers for the Stage 3 writers.

Stage 3 artifacts are written through a sibling ``.tmp`` file and renamed into
place, so an interrupted run leaves the previous file intact instead of a
half-written one (issue #1019).
"""

from __future__ import annotations

from pathlib import Path


def atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` through a sibling temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
