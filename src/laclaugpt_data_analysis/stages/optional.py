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
from .shared import PipelineContext, enabled, record_plugin_failure


def attempt(record: CanonicalRecord, name: str, call: Callable[[], object]) -> None:
    """Run one optional method, recording a failure instead of propagating it.

    The failure is stored in ``analysis.plugin_failures`` (see ``record_plugin_failure``), so a
    run that lost an extension is distinguishable from a run that never selected it.
    """
    try:
        call()
    except Exception as exc:  # noqa: BLE001 - isolation is the point of this function
        record_plugin_failure(record, name, exc)


def run_optional_stages(
    record: CanonicalRecord,
    *,
    provider: Any,
    ctx: PipelineContext,
    entries: Sequence[CodebookEntry] | None,
    model: str,
    model_for: Callable[[str, str], str],
    allow_cloud_fallback: bool | None = None,
) -> None:
    """Run whichever optional method this run selected, if any.

    Precedence is unchanged from the inline version: critical AI before DNA statement coding, and
    never both, so a run cannot silently execute two extensions because two flags were set.
    """
    if enabled(ctx, "critical_ai", default=False):
        from ..critical_ai import run_optional_critical_ai

        attempt(
            record,
            "critical_ai",
            lambda: run_optional_critical_ai(
                record,
                provider=provider,
                context=ctx,
                codebook_entries=entries,
                model=model,
                allow_cloud_fallback=allow_cloud_fallback,
            ),
        )
    elif enabled(ctx, "dna_statement_coding", default=False):
        from ..dna_statement_coding import run_optional_dna_statement_coding

        attempt(
            record,
            "dna_statement_coding",
            lambda: run_optional_dna_statement_coding(
                record,
                provider=provider,
                context=ctx,
                codebook_entries=entries,
                model=model_for("dna", model),
                allow_cloud_fallback=allow_cloud_fallback,
            ),
        )
