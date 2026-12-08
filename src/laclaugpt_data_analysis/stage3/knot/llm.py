"""Reserved Stage 3 LLM boundary; no prompt or extraction is approved yet."""

from __future__ import annotations

from typing import Any

from .schema import KnotAnalysis


class KnotPromptPending(NotImplementedError):
    """Tomi's Stage 3 prompt/code handoff has not arrived."""


def enrich_knot(record: Any, *, provider: Any) -> KnotAnalysis:
    """Placeholder that refuses to invent an interpretation.

    When the owner supplies the clean Stage 3 prompt and code contract, this
    function must record prompt id/version/SHA, validate strict ``KnotAnalysis``
    output against the record's evidence ids, and keep a failure local to the
    record.  It is deliberately not implemented.
    """
    del record, provider
    raise KnotPromptPending("Stage 3 prompt handoff pending")
