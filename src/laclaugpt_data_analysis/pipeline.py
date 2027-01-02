"""Canonical provider-neutral LLM-assisted analysis orchestration."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from .analysis_context import AnalysisContextBundle, build_analysis_context_bundle
from .canonical import (
    CanonicalRecord,
    DiscourseObject,
    Entity,
    Relation,
    RelationChain,
)
from .codebooks import CodebookEntry
from .llm.structured_output import chat_structured
from .memory.normalization import apply_accepted_memory
from .memory.retrieval import context_block, select_relevant_entries
from .models import ClassificationResult, Topic
from .prompt_library import load_prompt, prompt_provenance
from .research_record import ensure_research_layers


class EvidenceLinkedCandidate(BaseModel):
    """A candidate entity/term with linked evidence strings and an optional confidence score.

    Used as a child field inside ClassificationResult, Topic, or AnalysisProposal
    where each candidate represents one item from a discourse analysis pass.
    """

    label: str
    evidence: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty: str = ""


class RelationProposal(BaseModel):
    """A single proposed relation between two discourse elements, with supporting evidence."""

    relation_type: str
    source: str
    target: str
    evidence: list[str] = Field(default_factory=list)


class ChainProposal(BaseModel):
    """A proposed equivalence or difference chain linking multiple discourse elements."""

    chain_type: Literal["equivalence", "difference"]
    members: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class AnalysisProposal(BaseModel):
    """Backend-neutral output surface retaining useful legacy analytical vocabulary.

    This model carries the full set of fields that downstream code expects from
    an analysis step — entities, classifications, topics, themes, sentiments,
    stances, formations, signifiers, and nodal points.  It is the JSON serialised
    contract between the LLM call and the research-record insertion layer.
    """

    summary: str = ""
    entities: list[str] = Field(default_factory=list)
    classifications: dict[str, str] = Field(default_factory=dict)
    topics: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    themes: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    sentiments: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    stances: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    formations: list[str] = Field(default_factory=list)
    signifiers: list[str] = Field(default_factory=list)
    nodal_points: list[str] = Field(default_factory=list)
    floating_signifiers: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    empty_signifier_candidates: list[EvidenceLinkedCandidate] = Field(default_factory=list)
    imaginaries: list[str] = Field(default_factory=list)
    equivalence_chains: list[ChainProposal] = Field(default_factory=list)
    difference_chains: list[ChainProposal] = Field(default_factory=list)
    antagonisms: list[RelationProposal] = Field(default_factory=list)
    actor_entity_relations: list[RelationProposal] = Field(default_factory=list)
    uncertainty: list[str] = Field(default_factory=list)
    abstentions: list[str] = Field(default_factory=list)


def _append_stage_output(record: CanonicalRecord, name: str, output: dict[str, Any]) -> None:
    existing = record.intermediate.stage_outputs.get(name)
    if not isinstance(existing, list):
        existing = [] if existing is None else [existing]
    existing.append(output)
    record.intermediate.stage_outputs[name] = existing


def _evidence_ids(record: CanonicalRecord, quotes: list[str], prefix: str) -> list[str]:
    """Attach evidence, verifying each quote against the source.

    Delegates to the canonical-pipeline implementation so both entry points
    apply one policy: ``exact=True`` with offsets when a quote is found in the
    source, ``exact=False`` when it is not, and never a silent drop.
    """
    from .canonical_pipeline import _evidence_ids as _canonical_evidence_ids

    return _canonical_evidence_ids(record, quotes, prefix)


def _candidate_objects(
    record: CanonicalRecord,
    values: list[EvidenceLinkedCandidate],
    kind: str,
) -> list[DiscourseObject]:
    """Turn evidence-linked candidates into canonical objects, without upgrading their status.

    Every object keeps the evidence ids it was proposed with, stays ``PROVISIONAL``, and records whether
    a corpus is required to assess it at all.

    ``corpus_required`` covers ``floating_signifier``, ``empty_signifier`` and ``formation`` because each
    of those is a claim *about relations across documents*: that different actors pull a signifier apart,
    that it is used because it can mean anything, or that an actor belongs to a shared formation. A single
    document can propose the label but cannot establish it, so the flag is written into the object's
    metadata as ``corpus_validation_required`` and left for the researcher to act on. See
    ``docs/methods/RESEARCH_METHOD_GUIDE.md`` §4 and Phase 1 paper §3.4.
    """
    corpus_required = kind in {"floating_signifier", "empty_signifier", "formation"}
    return [
        DiscourseObject(
            object_id=f"{kind}:{index}",
            label=item.label,
            kind=kind,
            evidence_ids=_evidence_ids(record, item.evidence, f"{kind}:{index}"),
            confidence=item.confidence,
            uncertainty=item.uncertainty or None,
            review_status="PROVISIONAL",
            metadata={"corpus_validation_required": corpus_required},
        )
        for index, item in enumerate(values, start=1)
    ]


def _relations(
    record: CanonicalRecord,
    values: list[RelationProposal],
    prefix: str,
) -> list[Relation]:
    return [
        Relation(
            relation_id=f"{prefix}:{index}",
            relation_type=item.relation_type,
            source_ref=item.source,
            target_ref=item.target,
            evidence_ids=_evidence_ids(record, item.evidence, f"{prefix}:{index}"),
            review_status="PROVISIONAL",
        )
        for index, item in enumerate(values, start=1)
    ]


def _chains(
    record: CanonicalRecord,
    values: list[ChainProposal],
    chain_type: Literal["equivalence", "difference"],
) -> list[RelationChain]:
    return [
        RelationChain(
            chain_id=f"{chain_type}_chain:{index}",
            chain_type=chain_type,
            member_refs=item.members,
            evidence_ids=_evidence_ids(record, item.evidence, f"{chain_type}_chain:{index}"),
            review_status="PROVISIONAL",
        )
        for index, item in enumerate(values, start=1)
        if item.chain_type == chain_type and len(item.members) >= 2
    ]


def _prepare_analysis_request(
    record: CanonicalRecord,
    *,
    codebook_entries: list[CodebookEntry] | None,
    codebook_context_enabled: bool,
    codebook_context_limit: int,
    codebook_context_threshold: float,
    context_bundle: AnalysisContextBundle | None,
    project_context: str,
    theory_context: str,
    source_context: str,
    situational_context: str,
    memory_context: str,
    rag_context: str,
    context_profile: str,
    prompt_version: str,
):
    """Select codebook entries, render the task prompt and build the context bundle.

    Returns the bundle, its rendered prompt envelope, the audit snapshot, the selected codebook
    entries, the prompt resources and the rendered task (kept for prompt provenance).
    """
    entries = codebook_entries or []
    selected_entries, codebook_selection = select_relevant_entries(
        record.content.text,
        entries,
        enabled=codebook_context_enabled,
        limit=codebook_context_limit,
        threshold=codebook_context_threshold,
    )
    retrieved = (
        context_block(
            record.content.text,
            selected_entries,
            limit=len(selected_entries),
            threshold=0.0,
        )
        if selected_entries
        else ""
    )
    system_resource = load_prompt("laclau.system", version="v1")
    task_resource = load_prompt("laclau.document_analysis", version="v1")
    rendered_task = task_resource.render(
        source_url=record.source_url,
        source_text=record.content.text,
        codebook_context=retrieved or "(none available)",
    )
    bundle = context_bundle or build_analysis_context_bundle(
        record,
        task=rendered_task.text,
        project_background=project_context,
        theory_context=theory_context,
        source_profile=source_context,
        codebook_entries=selected_entries,
        situational_summary=situational_context,
        memory_context=memory_context,
        rag_context=rag_context,
        profile=context_profile,
    )
    envelope = bundle.prompt_envelope(record, prompt_version=prompt_version)
    context_audit = bundle.audit_snapshot()
    context_audit["codebook_selection"] = codebook_selection
    return (
        bundle,
        envelope,
        context_audit,
        selected_entries,
        system_resource,
        task_resource,
        rendered_task,
    )


def _apply_proposal(
    record: CanonicalRecord,
    proposal: AnalysisProposal,
    response: Any,
    *,
    selected_entries: list[CodebookEntry],
    now: datetime,
) -> None:
    """Write one model proposal into the record as PROVISIONAL, evidence-linked objects."""
    now = datetime.now(UTC)
    record.analysis.status = "analyzed"
    record.analysis.started_at = record.analysis.started_at or now
    record.analysis.completed_at = now
    record.analysis.summary = proposal.summary or None
    record.analysis.entities = [
        Entity(entity_id=f"entity:{index}", label=label, review_status="PROVISIONAL")
        for index, label in enumerate(proposal.entities, start=1)
    ]
    record.analysis.classifications = [
        ClassificationResult(
            label=label,
            task=task,
            model=response.provenance.actual_model,
            backend=(
                "ollama"
                if response.provenance.actual_mode in {"local", "cloud", "external"}
                else response.provenance.actual_mode
            ),
            source_url=record.source_url,
        )
        for task, label in sorted(proposal.classifications.items())
    ]
    record.analysis.topics = [
        Topic(
            topic_id=f"topic:{index}",
            canonical_label=item.label,
            metadata={
                "evidence_ids": _evidence_ids(record, item.evidence, f"topic:{index}"),
                "confidence": item.confidence,
                "uncertainty": item.uncertainty,
                "review_status": "PROVISIONAL",
            },
        )
        for index, item in enumerate(proposal.topics, start=1)
    ]
    record.analysis.themes = _candidate_objects(record, proposal.themes, "theme")
    record.analysis.sentiments = _candidate_objects(record, proposal.sentiments, "sentiment")
    record.analysis.stances = _candidate_objects(record, proposal.stances, "stance")
    record.analysis.floating_signifiers = _candidate_objects(
        record, proposal.floating_signifiers, "floating_signifier"
    )
    record.analysis.empty_signifier_candidates = _candidate_objects(
        record, proposal.empty_signifier_candidates, "empty_signifier"
    )
    record.analysis.signifiers = [
        DiscourseObject(
            object_id=f"signifiers:{index}",
            label=label,
            kind="signifier",
            review_status="PROVISIONAL",
        )
        for index, label in enumerate(proposal.signifiers, start=1)
    ]
    record.analysis.signifiers.extend(record.analysis.floating_signifiers)
    record.analysis.signifiers.extend(record.analysis.empty_signifier_candidates)
    for field in ("formations", "nodal_points", "imaginaries"):
        values = getattr(proposal, field)
        setattr(
            record.analysis,
            field,
            [
                DiscourseObject(
                    object_id=f"{field}:{index}",
                    label=label,
                    kind=field.rstrip("s"),
                    review_status="PROVISIONAL",
                    metadata={"corpus_validation_required": field == "formations"},
                )
                for index, label in enumerate(values, start=1)
            ],
        )
    record.analysis.equivalence_chains = _chains(record, proposal.equivalence_chains, "equivalence")
    record.analysis.difference_chains = _chains(record, proposal.difference_chains, "difference")
    record.analysis.antagonisms = _relations(record, proposal.antagonisms, "antagonism")
    record.analysis.actor_entity_relations = _relations(
        record, proposal.actor_entity_relations, "actor_entity_relation"
    )
    record.analysis.relations = [
        *record.analysis.antagonisms,
        *record.analysis.actor_entity_relations,
    ]
    record.analysis.uncertainty = proposal.uncertainty
    record.analysis.abstentions = proposal.abstentions
    record.analysis.codebook_refs = sorted({entry.label for entry in selected_entries})


def analyze_record(
    record: CanonicalRecord,
    *,
    provider,
    codebook_entries: list[CodebookEntry] | None = None,
    codebook_context_enabled: bool = True,
    codebook_context_limit: int = 8,
    codebook_context_threshold: float = 0.15,
    context_bundle: AnalysisContextBundle | None = None,
    project_context: str = "",
    theory_context: str = "",
    source_context: str = "",
    situational_context: str = "",
    memory_context: str = "",
    memory_store=None,
    rag_context: str = "",
    context_profile: str = "balanced",
    model: str = "auto",
    prompt_version: str = "analysis-v2-parity",
    allow_cloud_fallback: bool | None = None,
) -> CanonicalRecord:
    """Enrich one canonical record using the same canonical context semantics as staged runs.

    The compatibility entrypoint no longer sends only source text plus a codebook block.
    It renders the canonical PromptEnvelope through AnalysisContextBundle so callers may
    provide project/theory/source/situational/memory/RAG context with explicit trust roles.
    """
    (
        bundle,
        envelope,
        context_audit,
        selected_entries,
        system_resource,
        task_resource,
        rendered_task,
    ) = _prepare_analysis_request(
        record,
        codebook_entries=codebook_entries,
        codebook_context_enabled=codebook_context_enabled,
        codebook_context_limit=codebook_context_limit,
        codebook_context_threshold=codebook_context_threshold,
        context_bundle=context_bundle,
        project_context=project_context,
        theory_context=theory_context,
        source_context=source_context,
        situational_context=situational_context,
        memory_context=memory_context,
        rag_context=rag_context,
        context_profile=context_profile,
        prompt_version=prompt_version,
    )
    proposal, response = chat_structured(
        provider,
        AnalysisProposal,
        model=model,
        system_prompt=system_resource.text,
        user_prompt=envelope.render(),
        allow_cloud_fallback=allow_cloud_fallback,
    )

    now = datetime.now(UTC)
    _apply_proposal(record, proposal, response, selected_entries=selected_entries, now=now)
    prompt_meta = prompt_provenance(system_resource, task_resource, rendered=rendered_task)
    model_run = {
        **response.provenance.to_dict(),
        "prompt_version": prompt_version,
        "context_profile": bundle.profile,
        "context_audit": context_audit,
        "context_provenance": envelope.provenance_snapshot(),
        **prompt_meta,
    }
    record.analysis.model_runs.append(model_run)
    provenance = record.append_analysis_provenance(
        method="llm-assisted-analysis",
        model=response.provenance.actual_model,
        metadata={
            "provider": (
                "ollama"
                if response.provenance.actual_mode in {"local", "cloud", "external"}
                else response.provenance.actual_mode
            ),
            "prompt_version": prompt_version,
            "endpoint": response.provenance.endpoint,
            "fallback_used": response.provenance.fallback_used,
            "context_profile": bundle.profile,
            "context_audit": context_audit,
            **prompt_meta,
        },
    )
    for item in record.analysis.entities:
        item.provenance_id = provenance.provenance_id
    for collection in (
        record.analysis.themes,
        record.analysis.sentiments,
        record.analysis.stances,
        record.analysis.floating_signifiers,
        record.analysis.empty_signifier_candidates,
        record.analysis.formations,
        record.analysis.nodal_points,
        record.analysis.imaginaries,
    ):
        for item in collection:
            item.provenance_id = provenance.provenance_id
    for relation in (*record.analysis.antagonisms, *record.analysis.actor_entity_relations):
        relation.provenance_id = provenance.provenance_id
    for chain in (*record.analysis.equivalence_chains, *record.analysis.difference_chains):
        chain.provenance_id = provenance.provenance_id

    _append_stage_output(
        record,
        "llm_analysis",
        {
            "created_at": now.isoformat(),
            "prompt_version": prompt_version,
            **prompt_meta,
            "context_profile": bundle.profile,
            "context_audit": context_audit,
            "context_provenance": envelope.provenance_snapshot(),
            "model_run": model_run,
            "proposal": proposal.model_dump(mode="json"),
            "provenance_id": provenance.provenance_id,
        },
    )
    if memory_store is not None:
        apply_accepted_memory(record, memory_store)
        _append_stage_output(
            record,
            "memory_normalization",
            {
                "enabled": True,
                "resolver": "accepted_exact_alias_v1",
                "evidence_role": "continuity_not_source_evidence",
                "memory_refs": list(record.analysis.memory_refs),
            },
        )
    return ensure_research_layers(record)
