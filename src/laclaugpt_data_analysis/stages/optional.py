"""Optional (Phase 3) analytical methods, isolated from the canonical core (#949, #380).

The owner directive makes Phase 3 explicitly opt-in and says that its absence *or failure*
cannot block Phase 0-2. Absence was already honest -- nothing runs unless selected. Failure was
not: the calls sat inline in the runners, so a raise inside an extension escaped and failed the
whole document after the core had already succeeded.

Keeping the calls here has two purposes. It puts the isolation in one place instead of once per
entry point (`stages/runner.py` and `contextual_pipeline.py` both call an extension, and only one
of them gated on config), and it keeps the runners thin, which the pipeline-structure tests
require for a reason: a runner should sequence, not decide.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..stage_contract import stage_enabled
from .shared import PipelineContext, enabled, record_plugin_failure


def attempt(record: CanonicalRecord, name: str, call: Callable[[], object]) -> None:
    """Run one optional method, recording a failure instead of propagating it.

    The failure is stored in ``analysis.plugin_failures`` (see ``record_plugin_failure``), so a
    run that lost an extension is distinguishable from a run that never selected it.
    """
    previous = record.analysis.plugin_failures.get(name)
    try:
        call()
    except Exception as exc:  # noqa: BLE001 - optional failures must not block the core
        if record.analysis.plugin_failures.get(name) is previous:
            record_plugin_failure(record, name, exc)
        else:
            record.analysis.plugin_failures[name]["required"] = False
    else:
        record.analysis.plugin_failures.pop(name, None)


def _selected(ctx: PipelineContext, key: str, *, contextual: bool) -> bool:
    """Preserve the contextual adapter's legacy top-level configuration fallback."""
    if not contextual:
        return enabled(ctx, key, default=False)
    root = ctx.project_config
    flags = root.get("analysis")
    if isinstance(flags, dict) and key in flags:
        return stage_enabled(root, key)
    legacy = root.get(key)
    return isinstance(legacy, dict) and legacy.get("enabled") is True


def run_optional_stages(
    record: CanonicalRecord,
    *,
    provider: Any,
    ctx: PipelineContext,
    entries: Sequence[CodebookEntry] | None,
    model: str,
    model_for: Callable[[str, str], str] | None = None,
    allow_cloud_fallback: bool | None = None,
    contextual: bool = False,
) -> None:
    """Load each selected extension within its own guard, DNA before Critical AI."""

    def run_dna() -> None:
        from ..dna_statement_coding import run_optional_dna_statement_coding

        run_optional_dna_statement_coding(
            record,
            provider=provider,
            context=ctx,
            codebook_entries=entries,
            model=model_for("dna", model) if model_for else model,
            allow_cloud_fallback=allow_cloud_fallback,
        )

    def run_critical() -> None:
        from ..critical_ai import run_optional_critical_ai

        run_optional_critical_ai(
            record,
            provider=provider,
            context=ctx,
            codebook_entries=entries,
            model=model,
            allow_cloud_fallback=allow_cloud_fallback,
        )

    for key, method in (("dna_statement_coding", run_dna), ("critical_ai", run_critical)):
        if _selected(ctx, key, contextual=contextual):
            attempt(record, key, method)
