"""Per-strategy settings: disabled by default, explicit about project, model, tools and storage.

Configuration is JSON so that every strategy directory can ship one reviewable
``settings.example.json`` beside its code and a reader can see exactly what a run would do. Nothing
in this module reads a credential: keys live in the environment, named by the provider adapters, and
never in a settings file that could be committed.

Defaults are the ones a reviewer should be able to predict without opening the file: the strategy is
off, it processes a small batch, it never falls back to a cloud provider on its own, tools are off,
and storage is MongoDB because that is where the corpus already lives.

The provider vocabulary follows the repository rather than inventing a new one:
``ollama_local`` and ``ollama_cloud`` are served by :class:`OllamaProvider`, and ``qwen_cloud`` is the
OpenAI-compatible DashScope endpoint the AI26 analysis already runs on.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROVIDER_KINDS = ("ollama_local", "ollama_cloud", "qwen_cloud")
STORAGE_BACKENDS = ("mongo", "sqlite")


class StrategySettingsError(ValueError):
    """The settings describe a run that cannot be performed honestly."""


@dataclass(frozen=True)
class ProviderSettings:
    """Which model answers, and whether it is allowed to move off the local host."""

    kind: str = "ollama_local"
    model: str = ""
    endpoint: str = ""
    allow_cloud_fallback: bool = False
    timeout_seconds: int = 300

    def validate(self) -> None:
        if self.kind not in PROVIDER_KINDS:
            raise StrategySettingsError(
                f"provider.kind must be one of {PROVIDER_KINDS}, not {self.kind!r}"
            )
        if not self.model.strip():
            raise StrategySettingsError("provider.model is required when a strategy is enabled")
        if self.timeout_seconds < 1:
            raise StrategySettingsError("provider.timeout_seconds must be positive")


@dataclass(frozen=True)
class ToolSettings:
    """Optional tools. Off by default: a tool that runs without being asked changes the method."""

    graph_rag: bool = False
    graph_rag_mode: str = "hybrid"
    graph_rag_top_k: int = 10
    graph_rag_required: bool = False
    #: ``mongo`` is the existing semantic projection; ``sqlite`` reads a local AnalyticalGraph
    #: snapshot; ``sdk`` is a caller-supplied FalkorDB GraphRAG session adapter.
    graph_rag_backend: str = "mongo"
    graph_rag_sqlite_path: str = ""

    def validate(self) -> None:
        if self.graph_rag_mode not in {"none", "vector", "graph", "hybrid"}:
            raise StrategySettingsError(
                f"tools.graph_rag_mode must be none|vector|graph|hybrid, not {self.graph_rag_mode!r}"
            )
        if self.graph_rag_top_k < 1:
            raise StrategySettingsError("tools.graph_rag_top_k must be positive")
        if self.graph_rag_required and not self.graph_rag:
            raise StrategySettingsError("tools.graph_rag_required needs tools.graph_rag enabled")
        if self.graph_rag_backend not in {"mongo", "sqlite", "sdk"}:
            raise StrategySettingsError(
                f"tools.graph_rag_backend must be mongo|sqlite|sdk, not {self.graph_rag_backend!r}"
            )
        if (
            self.graph_rag
            and self.graph_rag_backend == "sqlite"
            and not self.graph_rag_sqlite_path.strip()
        ):
            raise StrategySettingsError(
                "tools.graph_rag_sqlite_path is required for the sqlite graph backend"
            )


@dataclass(frozen=True)
class StorageSettings:
    """Where results are written. MongoDB is canonical; SQLite is the local fallback profile."""

    backend: str = "mongo"
    database: str = ""
    collection: str = ""
    sqlite_path: str = ""

    def validate(self, *, project_id: str) -> None:
        if self.backend not in STORAGE_BACKENDS:
            raise StrategySettingsError(
                f"storage.backend must be one of {STORAGE_BACKENDS}, not {self.backend!r}"
            )
        if self.backend == "sqlite" and not self.sqlite_path.strip():
            raise StrategySettingsError("storage.sqlite_path is required for the sqlite backend")
        if self.backend == "sqlite" and not project_id.strip():
            raise StrategySettingsError("project_id is required for every storage backend")

    def collection_name(self, *, project_id: str) -> str:
        """Project-scoped collection: one project's strategy rows never mix with another's."""
        if self.collection.strip():
            return self.collection.strip()
        return f"{project_id}__strategy_results"


@dataclass(frozen=True)
class StrategySettings:
    """One strategy's resolved configuration for one run."""

    strategy: str
    version: str = "0.1.0"
    enabled: bool = False
    project_id: str = ""
    prompt_id: str = ""
    codebook_path: str = "codebook.json"
    batch_size: int = 5
    scan_limit: int = 100
    max_attempts: int = 2
    min_text_chars: int = 300
    max_input_chars: int = 12_000
    core_statuses: tuple[str, ...] = ("analyzed",)
    provider: ProviderSettings = field(default_factory=ProviderSettings)
    tools: ToolSettings = field(default_factory=ToolSettings)
    storage: StorageSettings = field(default_factory=StorageSettings)
    #: The directory the settings file was read from; relative paths resolve against it.
    base_dir: Path | None = None

    def validate(self) -> None:
        if not isinstance(self.enabled, bool):
            raise StrategySettingsError("enabled must be a boolean")
        if not self.strategy.strip():
            raise StrategySettingsError("strategy is required")
        if self.batch_size < 1:
            raise StrategySettingsError("batch_size must be positive")
        if self.scan_limit < self.batch_size:
            raise StrategySettingsError("scan_limit must be at least batch_size")
        if self.max_attempts < 1:
            raise StrategySettingsError("max_attempts must be positive")
        if self.max_input_chars < self.min_text_chars:
            raise StrategySettingsError("max_input_chars must be at least min_text_chars")
        if not self.core_statuses:
            raise StrategySettingsError("core_statuses must name at least one core status")
        if self.enabled and not self.project_id.strip():
            raise StrategySettingsError(
                "project_id is required when a strategy is enabled: an unscoped run would read "
                "every project's corpus"
            )
        if self.enabled:
            self.provider.validate()
            self.tools.validate()
        self.storage.validate(project_id=self.project_id)

    def resolve_path(self, raw: str) -> Path:
        path = Path(raw)
        if path.is_absolute() or self.base_dir is None:
            return path
        return (self.base_dir / path).resolve()

    def codebook_file(self) -> Path:
        return self.resolve_path(self.codebook_path)

    @classmethod
    def load(cls, path: str | Path, *, strategy: str | None = None) -> StrategySettings:
        """Read one settings file, refusing a file that belongs to a different strategy."""
        file = Path(path)
        payload = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise StrategySettingsError(f"{file.name} must contain a JSON object")
        declared = str(payload.get("strategy") or "")
        if strategy and declared and declared != strategy:
            raise StrategySettingsError(
                f"{file.name} configures {declared!r}, not {strategy!r}; "
                "copy settings.example.json into your own settings file instead of reusing another "
                "strategy's"
            )
        settings = cls(
            strategy=declared or (strategy or ""),
            version=str(payload.get("version") or "0.1.0"),
            enabled=payload.get("enabled", False),
            project_id=str(payload.get("project_id") or ""),
            prompt_id=str(payload.get("prompt_id") or ""),
            codebook_path=str(payload.get("codebook_path") or "codebook.json"),
            batch_size=int(payload.get("batch_size", 5)),
            scan_limit=int(payload.get("scan_limit", 100)),
            max_attempts=int(payload.get("max_attempts", 2)),
            min_text_chars=int(payload.get("min_text_chars", 300)),
            max_input_chars=int(payload.get("max_input_chars", 12_000)),
            core_statuses=tuple(
                str(value) for value in payload.get("core_statuses") or ["analyzed"]
            ),
            provider=ProviderSettings(**_section(payload, "provider")),
            tools=ToolSettings(**_section(payload, "tools")),
            storage=StorageSettings(**_section(payload, "storage")),
            base_dir=file.parent.resolve(),
        )
        settings.validate()
        return settings


def _section(payload: dict[str, Any], name: str) -> dict[str, Any]:
    value = payload.get(name) or {}
    if not isinstance(value, dict):
        raise StrategySettingsError(f"{name} must be a JSON object")
    allowed = {
        "provider": set(ProviderSettings.__dataclass_fields__),
        "tools": set(ToolSettings.__dataclass_fields__),
        "storage": set(StorageSettings.__dataclass_fields__),
    }[name]
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise StrategySettingsError(f"{name} has unknown keys: {unknown}")
    return value


def sha256_text(text: str) -> str:
    """Content hash used for prompt and codebook provenance."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
