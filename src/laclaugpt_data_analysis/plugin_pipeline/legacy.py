"""Legacy Laclau workflow adapter exposed as a plugin."""

from __future__ import annotations

from typing import Any, Callable, Mapping

from ..canonical import CanonicalRecord
from .contracts import PluginContext, PluginSpec


class LegacyLaclauPlugin:
    """Adapter making the existing canonical Laclau workflow a normal plugin.

    ``executor`` is intentionally injected so the core remains model/provider agnostic.
    Existing callers can wrap ``run_canonical_pipeline`` with their provider/context and
    return a CanonicalRecord; this adapter namespaces that analysis as plugin output.
    """

    spec = PluginSpec(
        name="laclau",
        version="1.0",
        method_id="laclau_discourse_analysis",
        method_version="1.0",
        interpretation_mode="theoretical_interpretive",
        scope="record",
        requires=frozenset({"text"}),
        produces=frozenset({"laclau"}),
        deterministic=False,
        prompt_ids=(
            "laclau.system:v1",
            "laclau.frame_analysis:v1",
            "laclau.summary_analysis:v1",
            "laclau.discourse_analysis:v1",
        ),
    )

    def __init__(self, executor: Callable[[CanonicalRecord, Mapping[str, Any]], CanonicalRecord]):
        self.executor = executor

    def process(
        self,
        record: CanonicalRecord,
        context: PluginContext,
        config: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        del context
        analyzed = self.executor(record.model_copy(deep=True), config)
        return analyzed.analysis.model_dump(
            mode="json", exclude={"plugin_results", "plugin_failures"}
        )
