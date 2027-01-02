"""Review-only structured projection of the Stage 2 narrative; no live writes."""
from typing import Literal

from pydantic import Field

from .step_1_discourse_theory import (
    DiscourseAnalysis,
    InputRecord,
    StrictModel,
    validate_analysis,
)


class DemandAssessment(StrictModel):
    demand_id: str
    role: Literal["democratic", "popular", "undetermined"]
    satisfaction: Literal["fulfilled", "partial", "unfulfilled", "unknown"]
    response_basis: Literal["reported", "observed", "unknown"]
    claimant: str | None
    addressee: str | None
    scope: str
    explanation: str
    evidence_ids: list[str] = Field(min_length=1)

class StructuredProjection(DiscourseAnalysis):
    demand_assessments: list[DemandAssessment]
    symbolic_consolidation_evidence_ids: list[str]
    frontier_evidence_ids: list[str]

SYSTEM_PROMPT = """Extract only interpretations already supported in the supplied narrative
and original source evidence. Do not expand, repair or invent the analysis. Preserve exact
evidence and node references, abstain on ambiguous mappings, and treat retrieved context
as background, not source evidence. Democratic demand means isolated relative to an
equivalential chain, not necessarily satisfied; popular means articulated with others into
a wider subjectivity. Satisfaction is independent; distinguish a speaker's report from
an observed response. Missing linkage is undetermined. A supported populist candidate
requires an internal frontier, linked demands and symbolic consolidation, each evidenced.
Do not infer hegemony from a single item. Return only JSON matching the schema.
Do not apply project-specific Phase 3 strategies."""

def validate_projection(record, result):
    validate_analysis(record, result)
    source_ids = {e.id for e in record.evidence if e.kind != "context"}
    nodes = {n.id: n for n in result.nodes}
    for item in [*result.nodes, *result.relations, *result.signifier_roles,
                 *result.demand_assessments]:
        if not set(item.evidence_ids) <= source_ids or not item.evidence_ids:
            raise ValueError("Interpretation requires source evidence, not context alone")
    seen = set()
    for demand in result.demand_assessments:
        if demand.demand_id in seen or demand.demand_id not in nodes or nodes[demand.demand_id].kind != "demand":
            raise ValueError("Invalid or duplicate demand assessment")
        seen.add(demand.demand_id)
        if demand.satisfaction != "unknown" and demand.response_basis == "unknown":
            raise ValueError("Known response requires evidence basis")
        if demand.role == "popular" and not any(
            e.kind == "equivalence" and demand.demand_id in (e.source, e.target)
            and e.source != e.target and nodes[e.source].kind == nodes[e.target].kind == "demand"
            for e in result.relations):
            raise ValueError("Popular demand requires linked demands")
    for ids in (result.symbolic_consolidation_evidence_ids, result.frontier_evidence_ids,
                result.populist_logic.evidence_ids):
        if not set(ids) <= source_ids:
            raise ValueError("Unknown or context-only evidence")
    if result.populist_logic.verdict == "supported_candidate":
        if not result.symbolic_consolidation_evidence_ids or not result.frontier_evidence_ids:
            raise ValueError("Missing frontier or symbolic consolidation evidence")
        if nodes[result.populist_logic.people_id].kind != "collective_identity":
            raise ValueError("People must reference a collective identity")
    if result.hegemonic_candidate is not None and result.hegemonic_candidate not in nodes:
        raise ValueError("Unknown hegemonic candidate")

def postprocess(envelope, model, *, chat=None, resolver=None):
    """Return a review bundle, not a database write or an asserted graph."""
    import json
    if chat is None:
        import ollama
        chat = ollama.chat
    record = InputRecord.model_validate({'source_id': envelope['source_id'], 'evidence': envelope['evidence']})
    response = chat(model=model, messages=[
        {"role":"system","content":SYSTEM_PROMPT},
        {"role":"user","content":json.dumps(envelope, ensure_ascii=False)},
    ], format=StructuredProjection.model_json_schema(), options={"temperature":0.0})
    result = StructuredProjection.model_validate_json(response["message"]["content"])
    validate_projection(record, result)
    # Resolver is an injected, authorized shared service, not a new identity registry.
    # No linking of discursive roles or theoretical signifiers as factual entities.
    links = []
    if resolver is not None:
        for node in result.nodes:
            if node.kind == "opponent":
                links.append({"node_id":node.id, "resolution":resolver(node.label)})
    data = result.model_dump(mode="json")
    return {"source_id":record.source_id, "narrative":envelope["narrative"],
            "structured":data, "entity_link_candidates":links,
            "graph":{"nodes":data["nodes"],"edges":data["relations"]},
            "review_status":"PROVISIONAL", "model":model,
            "evidence":envelope["evidence"], "context_status":envelope.get("context_status")}
