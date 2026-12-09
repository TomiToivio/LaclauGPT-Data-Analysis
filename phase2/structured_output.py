"""Turn one Stage 2 interpretation into the document Phase 2 stores (#802).

Order matters and is the scientific part of the step:

1. normalise entities and remap the graph, so what is stored is what was analysed;
2. re-run the locked validator on the remapped analysis — normalisation may not be allowed to
   create a document the theory's own referential rules reject;
3. compute the identity (source, project, prompt version, model) and the input checksum, so a
   re-run of the same interpretation replaces the same document instead of growing a pile;
4. attach provenance, and the graph context if any was supplied for the prompt.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .normalization import KEY_VERSION, remap_analysis
from .schema import (
    PROMPT_VERSION,
    SCHEMA_VERSION,
    DiscourseAnalysis,
    InputRecord,
    analysis_id,
    input_sha256,
    validate_analysis,
    validate_document,
)


def build_document(
    record: InputRecord,
    result: DiscourseAnalysis,
    *,
    model: str,
    project_id: str,
    collection_id: str,
    prompt_version: str = PROMPT_VERSION,
    created_at: str | None = None,
    graph_context: list[dict[str, Any]] | None = None,
    glossary_version: str | None = None,
) -> dict[str, Any]:
    """Normalise, validate and envelope one interpretation. No storage side effects."""
    normalised, merges = remap_analysis(result)
    validate_analysis(record, normalised)

    document: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "analysis_id": analysis_id(project_id, record.source_id, prompt_version, model),
        "source_id": record.source_id,
        "project_id": project_id,
        "collection_id": collection_id,
        "prompt_version": prompt_version,
        "model": model,
        "created_at": created_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "analysis": normalised.model_dump(mode="json"),
        "provenance": {
            "evidence_count": len(record.evidence),
            "input_sha256": input_sha256(record),
            "normalization_merged": len(merges),
            "graph_context_used": len(graph_context or []),
        },
        "normalization": {
            "key_version": KEY_VERSION,
            "merged": [merge.as_dict() for merge in merges],
        },
        "graph_context": list(graph_context or []),
    }
    if glossary_version:
        # Which glossary coded this record is part of its identity, not a detail: a memo produced under a
        # different glossary cannot be re-coded as if it were this one.
        document["provenance"]["glossary_version"] = glossary_version
    validate_document(document)
    return document


def stored_view(document: dict[str, Any]) -> dict[str, Any]:
    """The fields a dashboard or a reviewer reads, without the raw evidence envelope."""
    analysis = document["analysis"]
    return {
        "analysis_id": document["analysis_id"],
        "source_id": document["source_id"],
        "project_id": document["project_id"],
        "prompt_version": document["prompt_version"],
        "model": document["model"],
        "created_at": document["created_at"],
        "nodes": len(analysis["nodes"]),
        "relations": len(analysis["relations"]),
        "populist_verdict": analysis["populist_logic"]["verdict"],
        "merged": document["provenance"]["normalization_merged"],
        "graph_context_used": document["provenance"]["graph_context_used"],
    }
