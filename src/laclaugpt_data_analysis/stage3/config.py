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


class PoliticalScienceConfig(Model):
    """Parliamentary political-science strategy (#833). Entity resolution first; classification later."""

    enabled: bool = False
    #: Which entity types this run may link. Empty means "whatever the registry holds".
    entity_types: tuple[str, ...] = ()
    jurisdictions: tuple[str, ...] = ()
    min_score: float = 0.90
    min_margin: float = 0.05
    #: External reference adapters are opt-in and never default. A restricted project cannot enable them.
    external_adapters: tuple[str, ...] = ()
    #: A linking decision that was not reviewed may inform a report but may not become a graph identity.
    require_reviewed_links_for_graph: bool = True


class DiscourseGraphsConfig(Model):
    """Discourse Graphs exchange projection (#259). Optional strategy, off unless asked for."""

    enabled: bool = False
    export: Literal["none", "json", "obsidian"] = "none"
    vault_path: str = ""
    #: Only ``human_reviewed`` claims become ResearchClaim nodes. Lowering this is a scientific decision, not a
    #: convenience, so it is a configuration choice someone has to make on purpose.
    require_reviewed_claims: bool = True


class SignifierDossierConfig(Model):
    """Provenance-linked signifier dossier (#297, the seven lenses' first experiment).

    Off unless asked for. `max_passages` is a pilot bound, not a sampling policy: the experiment runs on a
    frozen sample of public, attributable passages and compares views on the same sample, so a larger
    corpus changes the study rather than improving the result.
    """

    enabled: bool = False
    sample_id: str = ""
    max_passages: int = Field(default=50, ge=2, le=500)
    min_occurrences: int = Field(default=2, ge=1)
    #: A relation of a signifier to itself is abstained rather than kept; this stays true in the pilot and
    #: changing it is a scientific decision.
    require_attribution: bool = True
    output_dir: str = ""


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
    discourse_graphs: DiscourseGraphsConfig = Field(default_factory=DiscourseGraphsConfig)
    signifier_dossier: SignifierDossierConfig = Field(default_factory=SignifierDossierConfig)
    political_science: PoliticalScienceConfig = Field(default_factory=PoliticalScienceConfig)

    @model_validator(mode="after")
    def _protect_ep24(self) -> "Stage3Config":
        if self.project_id.casefold() != "ep24":
            return self
        if self.graph.export in {"falkordb", "mongo", "csv"}:
            raise ValueError("EP24 cannot be exported to a shared/public graph artefact")
        if self.rag.enabled:
            raise ValueError("EP24 cannot enter a shared GraphRAG index")
        if self.discourse_graphs.enabled and self.discourse_graphs.export in {"obsidian", "json"}:
            raise ValueError("EP24 cannot export a Discourse Graphs vault or exchange file")
        if self.political_science.enabled and self.political_science.external_adapters:
            raise ValueError("EP24 cannot send names to external reference adapters")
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
