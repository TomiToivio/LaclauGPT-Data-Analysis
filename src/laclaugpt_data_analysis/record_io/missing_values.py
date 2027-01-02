"""Interpret spreadsheet placeholders consistently across source formats."""

from __future__ import annotations

from typing import Any


def _scalar(value: Any) -> str:
    # Historical exports use these placeholders for missing observations.
    # Preserve numeric zero and False, which can carry substantive meaning.
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none"} else text


def _none_if_blank(value: Any) -> str | None:
    return _scalar(value) or None
