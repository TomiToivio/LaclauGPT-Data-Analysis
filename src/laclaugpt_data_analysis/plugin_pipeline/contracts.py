"""Plugin contract and types: scope/interpretation literals, PluginSpec, PluginContext, plugin protocols, PluginSelection and PipelineResult."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Protocol, Sequence

from ..canonical import CanonicalRecord

PluginScope = Literal["record", "corpus"]
InterpretationMode = Literal[
    "exploratory_instrumentalist",
    "measurement",
    "theoretical_interpretive",
]


def _stable_hash(value: Mapping[str, Any]) -> str:
    payload = json.dumps(dict(value), ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class PluginSpec:
    """Versioned capability contract for one analytical method.

    ``name``/``version`` identify the software plugin. ``method_id`` and
    ``method_version`` identify the stable cross-repository research method. This
    distinction lets implementations evolve without silently changing the meaning of
    legacy AC/DT results.

    ``prompt_ids`` declares stable first-party/external prompt resources used by an
    LLM-assisted plugin. Prompt-free statistical/network plugins leave it empty.
    """

    name: str
    version: str
    scope: PluginScope = "record"
    requires: frozenset[str] = frozenset()
    produces: frozenset[str] = frozenset()
    dependencies: tuple[str, ...] = ()
    deterministic: bool = False
    model_dependencies: tuple[str, ...] = ()
    prompt_ids: tuple[str, ...] = ()
    config_schema_version: str = "1"
    method_id: str | None = None
    method_version: str | None = None
    interpretation_mode: InterpretationMode = "exploratory_instrumentalist"

    @property
    def stable_method_id(self) -> str:
        return self.method_id or self.name

    @property
    def stable_method_version(self) -> str:
        return self.method_version or self.version

    def validate(self) -> None:
        if not self.name.strip() or not self.version.strip():
            raise ValueError("plugin name/version must not be empty")
        if self.scope not in {"record", "corpus"}:
            raise ValueError(f"unsupported plugin scope: {self.scope}")
        if self.name in self.dependencies:
            raise ValueError("plugin cannot depend on itself")
        if any(not prompt_id.strip() for prompt_id in self.prompt_ids):
            raise ValueError("plugin prompt IDs must not be empty")
        if self.interpretation_mode not in {
            "exploratory_instrumentalist",
            "measurement",
            "theoretical_interpretive",
        }:
            raise ValueError(f"unsupported interpretation mode: {self.interpretation_mode}")
        if not self.stable_method_id.strip() or not self.stable_method_version.strip():
            raise ValueError("stable method id/version must not be empty")


@dataclass(slots=True)
class PluginContext:
    project_id: str = "default"
    run_id: str = ""
    worker_id: str = ""
    config_revision: str = ""
    codebook_revision: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class AnalysisPlugin(Protocol):
    spec: PluginSpec

    def process(
        self,
        record: CanonicalRecord,
        context: PluginContext,
        config: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


class CorpusAnalysisPlugin(Protocol):
    spec: PluginSpec

    def process_corpus(
        self,
        records: Sequence[CanonicalRecord],
        context: PluginContext,
        config: Mapping[str, Any],
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True, slots=True)
class PluginSelection:
    name: str
    config: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True


@dataclass(slots=True)
class PipelineResult:
    records: list[CanonicalRecord]
    sidecars: dict[str, Any] = field(default_factory=dict)
    failures: list[dict[str, Any]] = field(default_factory=list)

    def flat_rows(self) -> list[dict[str, Any]]:
        """Stable, dataframe-friendly projection without flattening plugin internals."""
        rows: list[dict[str, Any]] = []
        for record in self.records:
            rows.append(
                {
                    "schema_version": record.schema_version,
                    "source_url": record.source_url,
                    "platform": record.source.platform,
                    "source_type": record.source.source_type,
                    "author": record.source.author,
                    "created_at": record.source.created_at,
                    "text": record.content.text,
                    "analysis_status": record.analysis.status,
                    "plugin_results": json.dumps(
                        record.analysis.plugin_results,
                        ensure_ascii=False,
                        sort_keys=True,
                        default=str,
                    ),
                    "plugin_failures": json.dumps(
                        record.analysis.plugin_failures,
                        ensure_ascii=False,
                        sort_keys=True,
                        default=str,
                    ),
                    "human_summary": record.human_readable.summary,
                }
            )
        return rows
