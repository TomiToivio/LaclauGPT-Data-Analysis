"""Stage 3 configuration: optional, disabled by default, EP24 fail-closed."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import Field, model_validator

from ..models import Model


class KnotConfig(Model):
    enabled: bool = False
    use_llm: bool = False
    prompt_id: str = "stage3_knot_extraction"
    prompt_version: str = "v1"


class NormalizationConfig(Model):
    enabled: bool = False
    registry_path: str = ""
    registry_sha256: str = ""
    categories: tuple[str, ...] = ("entity", "person", "collective")


class FalkorDBConfig(Model):
    enabled: bool = False
    host: str = ""
    graph_name: str = ""


class GraphExportConfig(Model):
    export: Literal["none", "json", "csv", "mongo", "falkordb"] = "none"
    base_uri: str = "https://data.laclaugpt.local/graph"
    falkordb: FalkorDBConfig = Field(default_factory=FalkorDBConfig)


class RagConfig(Model):
    enabled: bool = False
    mode: Literal["none", "local", "neo4j"] = "none"
    top_k: int = Field(default=10, ge=1, le=100)


class Stage3Config(Model):
    enabled: bool = False
    project_id: str = Field(min_length=1)
    input_run_id: str = ""
    output_run_id: str = ""
    source_ids: tuple[str, ...] = ()
    knot: KnotConfig = Field(default_factory=KnotConfig)
    normalization: NormalizationConfig = Field(default_factory=NormalizationConfig)
    graph: GraphExportConfig = Field(default_factory=GraphExportConfig)
    rag: RagConfig = Field(default_factory=RagConfig)

    @model_validator(mode="after")
    def _protect_ep24(self) -> "Stage3Config":
        if self.project_id.casefold() != "ep24":
            return self
        if self.graph.export in {"falkordb", "mongo", "csv"}:
            raise ValueError("EP24 cannot be exported to a shared/public graph artefact")
        if self.rag.enabled:
            raise ValueError("EP24 cannot enter a shared GraphRAG index")
        return self


def load_config(path: str | Path) -> Stage3Config:
    """Load a YAML config; a missing or malformed file is an error, never a default."""
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"Stage 3 config not found: {target}")
    payload: Any = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Stage 3 config must be a YAML mapping: {target}")
    return Stage3Config.model_validate(payload)
