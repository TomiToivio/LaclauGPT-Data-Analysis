"""RDF project configuration, namespace constants and opt-in feature flags."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

RDF_PROFILE_VERSION = "1.0"
LACLAUGPT = "https://w3id.org/laclaugpt/"
DEFAULT_RESOURCE_BASE = LACLAUGPT + "resource"
PROV = "http://www.w3.org/ns/prov#"
DCTERMS = "http://purl.org/dc/terms/"
SCHEMA = "https://schema.org/"
OA = "http://www.w3.org/ns/oa#"
SKOS = "http://www.w3.org/2004/02/skos/core#"


class RDFValidationConfig(BaseModel):
    shacl: bool = True
    shapes_path: str | None = None


class RDFStoreConfig(BaseModel):
    backend: str = "file"
    path: str | None = None
    endpoint: str | None = None
    query_endpoint: str | None = None
    update_endpoint: str | None = None
    token: str | None = Field(default=None, repr=False)


class RDFGraphRAGConfig(BaseModel):
    enabled: bool = False
    max_nodes: int = Field(default=40, ge=1, le=500)
    max_edges: int = Field(default=80, ge=1, le=2000)


class RDFConfig(BaseModel):
    enabled: bool = False
    required: bool = False
    base_uri: str = DEFAULT_RESOURCE_BASE
    formats: list[str] = Field(default_factory=lambda: ["json-ld", "turtle", "nquads"])
    store: RDFStoreConfig = Field(default_factory=RDFStoreConfig)
    validation: RDFValidationConfig = Field(default_factory=RDFValidationConfig)
    graphrag: RDFGraphRAGConfig = Field(default_factory=RDFGraphRAGConfig)


def rdf_config(project_config: dict[str, Any] | None) -> RDFConfig:
    root = project_config or {}
    analysis = root.get("analysis") if isinstance(root.get("analysis"), dict) else {}
    raw = analysis.get("rdf") if isinstance(analysis.get("rdf"), dict) else {}
    return RDFConfig.model_validate(raw)


def rdf_enabled(project_config: dict[str, Any] | None) -> bool:
    return rdf_config(project_config).enabled


def graphrag_enabled(project_config: dict[str, Any] | None) -> bool:
    config = rdf_config(project_config)
    return config.enabled and config.graphrag.enabled


def _require_rdflib():
    try:
        import rdflib
    except ImportError as exc:  # pragma: no cover - optional dependency path
        raise RuntimeError(
            "RDF support requires `pip install laclaugpt-data-analysis[rdf]`"
        ) from exc
    return rdflib
