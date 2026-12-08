"""Phase 2 output schema: the Stage 2 interpretation as one stored document.

The scientific schema stays where Tomi owns it — ``discourse_theory/step_1_discourse_theory.py``
is TOMI-LOCKED, so this package imports its models and validator read-only instead of keeping a
second, drifting copy. What Phase 2 adds here is the *envelope*: identity, provenance, the
normalisation record, optional graph context, and the fields a Mongo collection needs to make a
re-run idempotent.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "phase2-1"
PROMPT_VERSION = "phase2-discourse-theory-v1"
NORMALIZATION_KEY_VERSION = "label-v1"

_LOCKED = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"


def _load_locked():
    """Import the locked Stage 2 module without modifying or copying it."""
    name = "step_1_discourse_theory"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _LOCKED)
    if spec is None or spec.loader is None:  # pragma: no cover - packaging error
        raise ImportError(f"cannot load the Stage 2 module from {_LOCKED}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


locked = _load_locked()

Evidence = locked.Evidence
InputRecord = locked.InputRecord
Candidate = locked.Candidate
Relation = locked.Relation
SignifierRole = locked.SignifierRole
PopulistLogic = locked.PopulistLogic
DiscourseAnalysis = locked.DiscourseAnalysis
validate_analysis = locked.validate_analysis
SYSTEM_PROMPT = locked.SYSTEM_PROMPT
NODE_KINDS = tuple(Candidate.model_fields["kind"].annotation.__args__)
RELATION_KINDS = tuple(Relation.model_fields["kind"].annotation.__args__)


def analysis_id(project_id: str, source_id: str, prompt_version: str, model: str) -> str:
    """The identity of one interpretation: same source, same prompt, same model, same document."""
    raw = "\x1f".join((project_id, source_id, prompt_version, model))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def input_sha256(record: InputRecord) -> str:
    payload = json.dumps(record.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


REQUIRED = (
    "schema_version",
    "analysis_id",
    "source_id",
    "project_id",
    "collection_id",
    "prompt_version",
    "model",
    "created_at",
    "analysis",
    "provenance",
    "normalization",
)


def validate_document(document: dict[str, Any]) -> None:
    """Structural checks only: identity, provenance and no silent schema drift."""
    missing = [field for field in REQUIRED if field not in document]
    if missing:
        raise ValueError(f"Phase 2 document is missing: {', '.join(missing)}")
    if document["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version {document['schema_version']!r}")
    expected = analysis_id(
        document["project_id"], document["source_id"], document["prompt_version"], document["model"]
    )
    if document["analysis_id"] != expected:
        raise ValueError("analysis_id does not match its own identity fields")
    analysis = document["analysis"]
    if analysis.get("source_id") != document["source_id"]:
        raise ValueError("analysis.source_id does not match the envelope")
    provenance = document["provenance"]
    for field in ("evidence_count", "input_sha256", "normalization_merged"):
        if field not in provenance:
            raise ValueError(f"provenance is missing {field}")
    normalization = document["normalization"]
    for field in ("key_version", "merged"):
        if field not in normalization:
            raise ValueError(f"normalization is missing {field}")


def document_schema() -> dict[str, Any]:
    """JSON Schema for the stored document, derived from the locked analysis model."""
    analysis_schema = DiscourseAnalysis.model_json_schema()
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/TomiToivio/LaclauGPT-Data-Analysis/phase2/schemas/phase2_discourse_theory.schema.json",
        "title": "Phase 2 discourse theory document",
        "type": "object",
        "required": list(REQUIRED),
        "properties": {
            "schema_version": {"const": SCHEMA_VERSION},
            "analysis_id": {"type": "string", "minLength": 32, "maxLength": 32},
            "source_id": {"type": "string", "minLength": 1},
            "project_id": {"type": "string", "minLength": 1},
            "collection_id": {"type": "string", "minLength": 1},
            "prompt_version": {"type": "string", "minLength": 1},
            "model": {"type": "string", "minLength": 1},
            "created_at": {"type": "string", "minLength": 10},
            "analysis": analysis_schema,
            "provenance": {
                "type": "object",
                "required": ["evidence_count", "input_sha256", "normalization_merged"],
                "properties": {
                    "evidence_count": {"type": "integer", "minimum": 1},
                    "input_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
                    "normalization_merged": {"type": "integer", "minimum": 0},
                    "graph_context_used": {"type": "integer", "minimum": 0},
                },
                "additionalProperties": True,
            },
            "normalization": {
                "type": "object",
                "required": ["key_version", "merged"],
                "properties": {
                    "key_version": {"type": "string"},
                    "merged": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["into", "from", "kind", "label"],
                            "properties": {
                                "into": {"type": "string"},
                                "from": {"type": "array", "items": {"type": "string"}},
                                "kind": {"type": "string"},
                                "label": {"type": "string"},
                            },
                            "additionalProperties": True,
                        },
                    },
                },
                "additionalProperties": True,
            },
            "graph_context": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "relation": {"type": "string"},
                        "neighbor": {"type": "string"},
                        "summary": {"type": "string"},
                    },
                    "additionalProperties": True,
                },
            },
            "review": {"type": "object"},
        },
        "additionalProperties": True,
    }
