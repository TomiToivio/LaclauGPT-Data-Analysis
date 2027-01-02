"""Optional RDF/Linked Data projection of canonical LaclauGPT records.

RDF is a semantic projection, never the canonical source of truth. Optional RDF
packages are imported only when RDF is explicitly enabled or an RDF API is called.
Implementations live in the sibling modules (config, materialize, validation,
stores, graphrag); this package re-exports the surface the old single module
exposed so existing imports keep working.
"""

from __future__ import annotations

from .config import (
    DCTERMS,
    DEFAULT_RESOURCE_BASE,
    LACLAUGPT,
    OA,
    PROV,
    RDF_PROFILE_VERSION,
    SCHEMA,
    SKOS,
    RDFConfig,
    RDFGraphRAGConfig,
    RDFStoreConfig,
    RDFValidationConfig,
    _require_rdflib,
    graphrag_enabled,
    rdf_config,
    rdf_enabled,
)
from .graphrag import (
    RDFContext,
    RDFMaterializationPlugin,
    import_profile_dataset,
    retrieve_subgraph,
    run_optional_rdf_postprocess,
)
from .materialize import (
    _language,
    _project_id,
    _review,
    _token,
    materialize_record,
    stable_uri,
)
from .stores import (
    FileRDFStore,
    RDFLibStore,
    RDFStore,
    SPARQLStore,
    build_store,
)
from .validation import (
    ValidationIssue,
    ValidationReport,
    _union_graph,
    serialize_dataset,
    validate_dataset,
)

__all__ = [
    "DCTERMS",
    "DEFAULT_RESOURCE_BASE",
    "FileRDFStore",
    "LACLAUGPT",
    "OA",
    "PROV",
    "RDFConfig",
    "RDFContext",
    "RDFGraphRAGConfig",
    "RDFLibStore",
    "RDFMaterializationPlugin",
    "RDFStore",
    "RDFStoreConfig",
    "RDFValidationConfig",
    "RDF_PROFILE_VERSION",
    "SCHEMA",
    "SKOS",
    "SPARQLStore",
    "ValidationIssue",
    "ValidationReport",
    "_language",
    "_project_id",
    "_require_rdflib",
    "_review",
    "_token",
    "_union_graph",
    "build_store",
    "graphrag_enabled",
    "import_profile_dataset",
    "materialize_record",
    "rdf_config",
    "rdf_enabled",
    "retrieve_subgraph",
    "run_optional_rdf_postprocess",
    "serialize_dataset",
    "stable_uri",
    "validate_dataset",
]
