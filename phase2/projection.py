"""Stage 2 step 2 as a canonical document: projection envelope, receipt, graph, dataframe (#929).

The scientific core stays TOMI-LOCKED in ``discourse_theory/step_1_discourse_theory.py`` and the
step-2 extraction prompt/schema in ``discourse_theory/step_2_postprocess.py``. This module does
what the review specification listed as still missing, and nothing else:

* **an envelope** for a ``StructuredProjection`` — stable identity, the two prompt hashes, the
  scope, and an evidence revision receipt, so a stored reading can be reproduced later;
* **a graph projection** with stable node ids that are *not* the model's local ids, because a
  local id is only unique inside one document;
* **a Pandas adapter**, so the legacy dataframe consumers can read Stage 2 output without the
  Mongo dependency.

What it deliberately does not do: re-interpret, repair or extend the narrative; invent evidence;
write to Mongo (``phase2.store`` owns that, unchanged); or make the graph mandatory.

The step-2 module is imported read-only through the same file-path loader ``phase2.schema`` uses
for the locked core, so there is no second, drifting copy of the prompt or the schema.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from .schema import (
    SCHEMA_VERSION,
    InputRecord,
    analysis_id,
    input_sha256,
    validate_analysis,
)

_LOCKED_STEP1 = (
    Path(__file__).resolve().parents[1] / "discourse_theory" / "step_1_discourse_theory.py"
)
_STEP2 = Path(__file__).resolve().parents[1] / "discourse_theory" / "step_2_postprocess.py"

#: Bumped when the meaning of the projection envelope changes. Part of stored identity.
PROJECTION_VERSION = "phase2-projection-v1"

#: The step-2 stage name, recorded so a reader can tell a projection document from a step-1 one.
STAGE = "stage2_step2"


def _load(name: str, path: Path):
    """Import a module by file path without copying it (the core must not be forked)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:  # pragma: no cover - packaging error
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


#: Step-2 does ``from .step_1_discourse_theory import …``, so it has to be loaded as a submodule of
#: a package. This synthetic package exists only for that relative import, and its ``step_1``
#: attribute is the *same module object* ``phase2.schema`` loads — two copies would mean two
#: ``DiscourseAnalysis`` classes, and every isinstance check between them would quietly fail.
_PKG = "_laclaugpt_discourse_theory"


def _package():
    module = sys.modules.get(_PKG)
    if module is not None:
        return module
    import types

    package = types.ModuleType(_PKG)
    package.__path__ = [str(_LOCKED_STEP1.parent)]  # type: ignore[attr-defined]
    sys.modules[_PKG] = package
    return package


def _step1():
    package = _package()
    module = _load("step_1_discourse_theory", _LOCKED_STEP1)
    sys.modules[f"{package.__name__}.step_1_discourse_theory"] = module
    return module


def _step2():
    package = _package()
    _step1()
    name = f"{package.__name__}.step_2_postprocess"
    if name in sys.modules:
        return sys.modules[name]
    return _load(name, _STEP2)


def prompt_hashes() -> dict[str, str]:
    """The exact prompts a stored projection was produced under.

    A version string is a human label; a hash is evidence. Both are recorded because a prompt can
    be edited without anyone remembering to bump the label.
    """
    step1 = _load("step_1_discourse_theory", _LOCKED_STEP1)
    step2 = _step2()
    return {
        "step1_sha256": hashlib.sha256(step1.SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
        "step2_sha256": hashlib.sha256(step2.SYSTEM_PROMPT.encode("utf-8")).hexdigest(),
    }


def evidence_receipt(record: InputRecord) -> dict[str, Any]:
    """What evidence the reading was allowed to cite, and its revision.

    ``input_sha256`` covers the whole record; the per-id digest lets a reader prove that a *named*
    evidence item is unchanged even when other items in the envelope were edited. A context item is
    listed separately because it can never carry an interpretation on its own.
    """
    source_ids = sorted(item.id for item in record.evidence if item.kind != "context")
    context_ids = sorted(item.id for item in record.evidence if item.kind == "context")
    per_item = {
        item.id: hashlib.sha256(
            "\x1f".join((item.source_id, item.locator, item.text)).encode("utf-8")
        ).hexdigest()[:32]
        for item in record.evidence
    }
    return {
        "source_id": record.source_id,
        "source_evidence_ids": source_ids,
        "context_evidence_ids": context_ids,
        "evidence_count": len(record.evidence),
        "input_sha256": input_sha256(record),
        "evidence_sha256": per_item,
    }


def _normalise_label(label: str) -> str:
    """Lookup-only key: NFC-ish whitespace/casefold collapse. Never stored as identity."""
    return " ".join(label.split()).casefold()


def merged_nodes(nodes: Iterable[Any]) -> tuple[list[Any], dict[str, str]]:
    """Merge nodes whose normalised label and kind agree, keeping the first id as canonical.

    This is the same rule ``phase2.normalization`` applies, restated here because a projection has
    to be internally consistent on its own; the mapping is returned so a caller can see what moved.
    """
    canonical: dict[tuple[str, str], str] = {}
    mapping: dict[str, str] = {}
    kept: list[Any] = []
    for node in nodes:
        key = (_normalise_label(node.label), node.kind)
        if key in canonical:
            mapping[node.id] = canonical[key]
            continue
        canonical[key] = node.id
        mapping[node.id] = node.id
        kept.append(node)
    return kept, mapping


def graph_projection(
    projection: Any, *, source_id: str, namespace: str | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Stable graph nodes and edges for a projection.

    A node id is ``<namespace>:<source>:<local id>`` because a model's ``n1`` is only unique inside
    one document; two records both containing ``n1`` are not the same node. Relations whose
    endpoints did not survive normalisation are dropped rather than left dangling.
    """
    prefix = f"{namespace or 'stage2'}:{source_id}"
    nodes, mapping = merged_nodes(projection.nodes)
    ids = {node.id for node in nodes}
    graph_nodes = [
        {
            "id": f"{prefix}:{node.id}",
            "local_id": node.id,
            "label": node.label,
            "kind": node.kind,
            "evidence_ids": list(node.evidence_ids),
        }
        for node in nodes
    ]
    graph_edges = [
        {
            "id": f"{prefix}:edge:{index}",
            "source": f"{prefix}:{mapping[edge.source]}",
            "target": f"{prefix}:{mapping[edge.target]}",
            "kind": edge.kind,
            "evidence_ids": list(edge.evidence_ids),
        }
        for index, edge in enumerate(projection.relations)
        if edge.source in ids
        and edge.target in ids
        and mapping[edge.source] != mapping[edge.target]
    ]
    remapped_demands = {
        assessment.demand_id: mapping.get(assessment.demand_id, assessment.demand_id)
        for assessment in projection.demand_assessments
    }
    return {
        "nodes": graph_nodes,
        "edges": graph_edges,
        "demands": [
            {
                "id": f"{prefix}:{remapped_demands[assessment.demand_id]}",
                "role": assessment.role,
                "satisfaction": assessment.satisfaction,
                "response_basis": assessment.response_basis,
                "evidence_ids": list(assessment.evidence_ids),
            }
            for assessment in projection.demand_assessments
        ],
    }


def build_projection_document(
    record: InputRecord,
    projection: Any,
    *,
    model: str,
    project_id: str,
    collection_id: str,
    scope: str | None = None,
    prompt_version: str = PROJECTION_VERSION,
    created_at: str | None = None,
    context_status: str | None = None,
    stage1_receipt: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Envelope one validated projection as a canonical, reproducible document.

    Raises ``ValueError`` when the projection is not already internally valid — this function never
    repairs an interpretation. It also refuses a projection whose narrative cited context as
    evidence, which is the one rule the step-2 validator exists to enforce.
    """
    contract = projection_contract(projection)
    contract["validate_projection"](record, projection)
    contract["validate_analysis"](record, projection)

    hashes = prompt_hashes()
    receipt = evidence_receipt(record)
    document: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "analysis_id": analysis_id(project_id, record.source_id, prompt_version, model),
        "source_id": record.source_id,
        "project_id": project_id,
        "collection_id": collection_id,
        "stage": STAGE,
        "prompt_version": prompt_version,
        "model": model,
        "created_at": created_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "scope": scope or collection_id,
        "analysis": projection.model_dump(mode="json"),
        "provenance": {
            "evidence_count": receipt["evidence_count"],
            "input_sha256": receipt["input_sha256"],
            "normalization_merged": 0,
            "graph_context_used": 0,
            "prompt_hashes": hashes,
            "projection_version": PROJECTION_VERSION,
            "stage": STAGE,
        },
        "normalization": {"key_version": "label-v1", "merged": []},
        "evidence_receipt": receipt,
        "graph": graph_projection(projection, source_id=record.source_id),
        "context_status": context_status or "none",
    }
    if stage1_receipt is not None:
        # Which modalities were absent, and which Stage 1 readings were withheld, is part of what a
        # reading of this record means. Stored with the document rather than left in a log.
        document["stage1_handoff"] = dict(stage1_receipt)
    validate_projection_document(document)
    check_privacy(document)
    check_context(document)
    return document


def projection_contract(projection: Any) -> dict[str, Any]:
    """Find the validator that belongs to the projection's own class.

    A projection can come from one of two legitimate contracts: the step-2 prototype, or the richer
    review projection in ``analysis/review_projection.py`` that adds isolation and response evidence
    (#934). Those classes may even be loaded from two different module objects, so an ``isinstance``
    check against one named class rejects the other for no scientific reason.

    The rule is therefore: validate with the contract that *produced* the projection, and never
    coerce it down to the prototype — coercion would silently drop the extra evidence fields, which
    are exactly the integrity links the review path exists to keep.
    """
    if not hasattr(projection, "model_dump"):
        raise TypeError(
            "projection must be a Stage 2 projection model, not a narrative or a mapping"
        )
    module = sys.modules.get(type(projection).__module__)
    candidates = [module, _step2()]
    for candidate in candidates:
        if candidate is None:
            continue
        validate_projection = getattr(candidate, "validate_projection", None)
        if validate_projection is None:
            continue
        # ``validate_analysis`` here is the locked one imported at module scope, used only when the
        # projection's own module does not carry a validator of its own.
        checker = getattr(candidate, "validate_analysis", None) or validate_analysis
        return {"validate_projection": validate_projection, "validate_analysis": checker}
    raise TypeError(
        "projection must be a Stage 2 projection with a validator, not a narrative or a dict"
    )


def validate_projection_document(document: Mapping[str, Any]) -> None:
    """Structural checks for a projection document; identity and receipt must agree."""
    for field in (
        "schema_version",
        "analysis_id",
        "source_id",
        "project_id",
        "collection_id",
        "stage",
        "prompt_version",
        "model",
        "created_at",
        "scope",
        "analysis",
        "provenance",
        "evidence_receipt",
        "graph",
    ):
        if field not in document:
            raise ValueError(f"projection document is missing {field}")
    if document["stage"] != STAGE:
        raise ValueError(f"unsupported stage {document['stage']!r}")
    expected = analysis_id(
        document["project_id"], document["source_id"], document["prompt_version"], document["model"]
    )
    if document["analysis_id"] != expected:
        raise ValueError("analysis_id does not match its own identity fields")
    receipt = document["evidence_receipt"]
    if receipt["input_sha256"] != document["provenance"]["input_sha256"]:
        raise ValueError("evidence receipt and provenance disagree about the input digest")
    if receipt["source_id"] != document["source_id"]:
        raise ValueError("evidence receipt belongs to another source")
    prefix = f"stage2:{document['source_id']}:"
    for node in document["graph"]["nodes"]:
        if not node["id"].startswith(prefix):
            raise ValueError("graph node id does not carry its source")
    endpoints = {node["id"] for node in document["graph"]["nodes"]}
    for edge in document["graph"]["edges"]:
        if edge["source"] not in endpoints or edge["target"] not in endpoints:
            raise ValueError("graph edge refers to a node that is not in this document")
    handoff = document.get("stage1_handoff")
    if handoff:
        recordable = set(receipt["source_evidence_ids"])
        claimed = set(handoff.get("source_evidence_ids") or []) | set(
            handoff.get("observation_ids") or []
        )
        if not claimed <= recordable:
            raise ValueError("stage1_handoff names evidence that is not in this document")
    hashes = document["provenance"].get("prompt_hashes") or {}
    for key in ("step1_sha256", "step2_sha256"):
        value = hashes.get(key, "")
        if len(value) != 64:
            raise ValueError(f"prompt hash {key} is missing or malformed")


# --- Pandas adapter -----------------------------------------------------------------------------


def documents_to_frame(documents: Iterable[Mapping[str, Any]]):
    """One row per projected document, for the legacy dataframe consumers.

    Nested material is flattened to JSON strings rather than exploded: a reader who needs the graph
    should read ``graph``, and a frame that silently duplicates rows per edge is how a count stops
    matching its denominator. ``role_democratic``/``role_popular``/``role_undetermined`` are counts,
    not labels, so an empty cell means "not measured" rather than "zero of something".
    """
    try:
        import pandas as pd
    except ImportError as exc:  # pragma: no cover - the test extra installs pandas
        raise RuntimeError("the dataframe adapter needs pandas installed") from exc

    rows: list[dict[str, Any]] = []
    for document in documents:
        analysis = document.get("analysis") or {}
        logic = analysis.get("populist_logic") or {}
        demands = analysis.get("demand_assessments") or []
        roles = {"democratic": 0, "popular": 0, "undetermined": 0}
        satisfaction = {"fulfilled": 0, "partial": 0, "unfulfilled": 0, "unknown": 0}
        for demand in demands:
            roles[demand.get("role", "undetermined")] = (
                roles.get(demand.get("role", "undetermined"), 0) + 1
            )
            key = demand.get("satisfaction", "unknown")
            satisfaction[key] = satisfaction.get(key, 0) + 1
        rows.append(
            {
                "analysis_id": document.get("analysis_id"),
                "source_id": document.get("source_id"),
                "project_id": document.get("project_id"),
                "collection_id": document.get("collection_id"),
                "stage": document.get("stage", "stage2_step2"),
                "model": document.get("model"),
                "prompt_version": document.get("prompt_version"),
                "created_at": document.get("created_at"),
                "scope": document.get("scope"),
                "context_status": document.get("context_status"),
                "populist_verdict": logic.get("verdict"),
                "hegemonic_candidate": analysis.get("hegemonic_candidate"),
                "node_count": len((document.get("graph") or {}).get("nodes") or []),
                "edge_count": len((document.get("graph") or {}).get("edges") or []),
                "demand_count": len(demands),
                "demand_role_democratic": roles["democratic"],
                "demand_role_popular": roles["popular"],
                "demand_role_undetermined": roles["undetermined"],
                "demand_satisfaction_fulfilled": satisfaction["fulfilled"],
                "demand_satisfaction_partial": satisfaction["partial"],
                "demand_satisfaction_unfulfilled": satisfaction["unfulfilled"],
                "demand_satisfaction_unknown": satisfaction["unknown"],
                "evidence_count": (document.get("provenance") or {}).get("evidence_count"),
                "input_sha256": (document.get("provenance") or {}).get("input_sha256"),
                "narrative": analysis.get("narrative"),
                "signifier_roles": json.dumps(
                    analysis.get("signifier_roles") or [], ensure_ascii=False
                ),
                "demands": json.dumps(demands, ensure_ascii=False),
            }
        )
    columns = [
        "analysis_id",
        "source_id",
        "project_id",
        "collection_id",
        "stage",
        "model",
        "prompt_version",
        "created_at",
        "scope",
        "context_status",
        "populist_verdict",
        "hegemonic_candidate",
        "node_count",
        "edge_count",
        "demand_count",
        "demand_role_democratic",
        "demand_role_popular",
        "demand_role_undetermined",
        "demand_satisfaction_fulfilled",
        "demand_satisfaction_partial",
        "demand_satisfaction_unfulfilled",
        "demand_satisfaction_unknown",
        "evidence_count",
        "input_sha256",
        "narrative",
        "signifier_roles",
        "demands",
    ]
    return pd.DataFrame(rows, columns=columns)


# --- persistence ---------------------------------------------------------------------------------

#: The collection a projection document belongs in. Separate from ``phase2__analyses`` on purpose:
#: a projection is a different reading with a different prompt and a different failure mode, and
#: mixing them would make "how many records were interpreted" depend on which stage wrote last.
#: The name is derived from the shared namespace registry (``ProjectNamespace.mongo_collection``)
#: so there is one collection vocabulary, not two.
PROJECTION_COLLECTION = "phase2__projections"
PROJECTION_KIND = "projections"

#: Context states a projection may record. ``denied`` is a real state: an adapter was asked for and
#: refused, and that is not the same as RAG being off.
CONTEXT_STATES = ("none", "prefetch", "denied")


def collection_name(project_id: str | None = PROJECTION_COLLECTION.split("__")[0]) -> str:
    """``<project>__projections``, the same derivation ``DistributedNamespace`` uses."""
    return f"{project_id}__{PROJECTION_KIND}"


def save(
    collection: Any,
    document: Mapping[str, Any],
    *,
    ensure_index: bool = True,
) -> dict[str, Any]:
    """Validate and persist one projection document; returns what the caller can log.

    The document is validated *before* the write, so a structurally broken reading never reaches a
    collection that a dashboard reads. Persistence itself is ``phase2.store``'s upsert: the same
    identity replaces the same document and keeps its first ``created_at``, which is what makes a
    re-run idempotent rather than a second reading.
    """
    from . import store

    validate_projection_document(document)
    if ensure_index:
        store.ensure_indexes(collection)
    summary = store.upsert_document(collection, dict(document))
    summary["collection"] = getattr(collection, "name", None)
    summary["stage"] = document["stage"]
    return summary


def load(collection: Any, identity: str) -> dict[str, Any] | None:
    """Read one projection back and re-validate it; an unreadable document is an error, not a gap."""
    from . import store

    document = store.get_document(collection, identity)
    if document is not None:
        validate_projection_document(document)
    return document


def _privacy_violations(document: Mapping[str, Any]) -> list[str]:
    """Fields that would put source text or an identity into a stored projection.

    A projection document stores evidence *ids* and digests, never the evidence text: the text
    already lives in the record it belongs to, and copying it into a second collection multiplies
    every disclosure and every deletion. Node labels are the model's short paraphrases and are
    kept; the narrative is the reading itself and is kept. Evidence text is not.
    """
    violations: list[str] = []
    for node in (document.get("graph") or {}).get("nodes") or []:
        for forbidden in ("text", "evidence_text", "author", "author_id", "user_id", "email"):
            if forbidden in node:
                violations.append(f"graph node {node.get('id')} carries {forbidden}")
    receipt = document.get("evidence_receipt") or {}
    for forbidden in ("text", "texts", "content"):
        if forbidden in receipt:
            violations.append(f"evidence receipt carries {forbidden}")
    if not receipt.get("source_evidence_ids"):
        violations.append("evidence receipt names no source evidence")
    return violations


def check_privacy(document: Mapping[str, Any]) -> None:
    """Raise when a projection document would carry source text or a personal identifier."""
    violations = _privacy_violations(document)
    if violations:
        raise ValueError("; ".join(violations))


def check_context(document: Mapping[str, Any]) -> None:
    """Context is a named state, and ``prefetch`` requires evidence that something was prefetched.

    ``none`` (off) and ``denied`` (asked and refused) must stay distinguishable, because collapsing
    them would make a policy refusal look like a configuration choice.
    """
    state = document.get("context_status") or "none"
    if state not in CONTEXT_STATES:
        raise ValueError(f"unknown context_status {state!r}; expected one of {CONTEXT_STATES}")
    receipt = document.get("evidence_receipt") or {}
    has_context = bool(receipt.get("context_evidence_ids"))
    if state == "prefetch" and not has_context:
        raise ValueError("context_status=prefetch but no context evidence was supplied")
    if state != "prefetch" and has_context:
        raise ValueError(
            f"context evidence supplied but context_status={state!r}; the state must name it"
        )
