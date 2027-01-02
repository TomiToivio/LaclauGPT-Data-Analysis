"""Turn one record and a coded batch into evidence-linked canonical statements (envelope, spans, agreement)."""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, Any

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..context_envelope import PromptEnvelope, build_prompt_envelope
from ..discourse_network.models import DiscourseStatement, EvidenceSpan, Stance, ValidationStatus
from ..parliamentary_speech import is_parliamentary_speech, parliamentary_context, speaker_id
from .models import DNAStatementCandidate, DNAStatementCodingConfig

if TYPE_CHECKING:
    from ..canonical_pipeline import PipelineContext


def _memory_text(entries: list[CodebookEntry]) -> str:
    rows: list[str] = []
    for entry in entries:
        aliases = ", ".join(entry.aliases)
        rows.append(
            f"- {entry.kind}: {entry.label}" + (f" (aliases: {aliases})" if aliases else "")
        )
    return "\n".join(rows)


def _filtered_previous_analysis(record: CanonicalRecord) -> str:
    selected: dict[str, Any] = {}
    for name, value in record.intermediate.stage_outputs.items():
        folded = name.casefold()
        if (
            name
            in {
                "preprocess",
                "preprocess_contract",
                "summary_preanalysis",
                "multimodal_synthesis",
                "castells_context",
                "discourse_analysis",
            }
            or "laclau" in folded
        ):
            selected[name] = value
    return json.dumps(
        {
            "frame_analysis": record.intermediate.frame_analysis,
            "stage_outputs": selected,
            "note": (
                "These are PRIOR_ANALYSIS proposals, not SOURCE_EVIDENCE. "
                "Use them only for disambiguation and candidate normalization."
            ),
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
        indent=2,
    )


def _build_envelope(
    record: CanonicalRecord,
    context: "PipelineContext",
    config: DNAStatementCodingConfig,
    entries: list[CodebookEntry],
    task: str,
) -> PromptEnvelope:
    envelope = build_prompt_envelope(
        record,
        task=task,
        project_context=context.project_context,
        source_context=context.source_context,
        situational_context=(
            context.situational_context if config.include_periodic_context else ""
        ),
        memory_context="\n".join(
            part for part in (context.memory_context, _memory_text(entries)) if part
        ),
        rag_context=(context.rag_context if config.include_rag else ""),
        context_provenance=context.provenance,
        prompt_version=f"dna-statement-coding:{config.prompt_version}",
    )
    envelope.previous_analysis.text = (
        _filtered_previous_analysis(record) if config.include_prior_analysis else ""
    )
    return envelope


def _slug(value: str) -> str:
    value = re.sub(r"[^\w]+", "-", value.casefold(), flags=re.UNICODE).strip("-")
    return value[:80] or "unknown"


def _stable_id(prefix: str, label: str) -> str:
    digest = hashlib.sha256(label.strip().casefold().encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{_slug(label)}:{digest}"


def _record_id(record: CanonicalRecord) -> str:
    if is_parliamentary_speech(record.source.model_dump()):
        return record.source_url
    if record.source_native_ids:
        key = sorted(record.source_native_ids)[0]
        return f"{key}:{record.source_native_ids[key]}"
    return record.source_url


def _validated_span(text: str, candidate: DNAStatementCandidate) -> EvidenceSpan:
    quote = candidate.evidence_text
    if candidate.start is not None and candidate.stop is not None:
        if 0 <= candidate.start < candidate.stop <= len(text):
            if text[candidate.start : candidate.stop] == quote:
                return EvidenceSpan(
                    quote=quote,
                    start_char=candidate.start,
                    end_char=candidate.stop,
                    exact=True,
                )
    start = text.find(quote) if quote else -1
    if start >= 0:
        return EvidenceSpan(
            quote=quote,
            start_char=start,
            end_char=start + len(quote),
            exact=True,
        )
    return EvidenceSpan(quote=quote, exact=False)


def _agreement(candidate: DNAStatementCandidate) -> tuple[Stance, bool]:
    if candidate.agreement_status != "coded" or candidate.agreement is None:
        return Stance.UNKNOWN, True
    return (Stance.SUPPORT if candidate.agreement else Stance.OPPOSE), False


def _candidate_to_statement(
    record: CanonicalRecord,
    candidate: DNAStatementCandidate,
    *,
    index: int,
    config: DNAStatementCodingConfig,
    model: str,
    model_provider: str | None,
    codebook_version: str | None,
    prompt_meta: dict[str, Any],
) -> DiscourseStatement:
    person_label = (
        candidate.person.label.strip() if candidate.person and candidate.person.label else ""
    )
    org_label = (
        candidate.organization.label.strip()
        if candidate.organization and candidate.organization.label
        else ""
    )
    actor_label = person_label or org_label
    actor_id = (
        candidate.person.id
        if person_label and candidate.person and candidate.person.id
        else candidate.organization.id
        if org_label and candidate.organization and candidate.organization.id
        else _stable_id("actor", actor_label)
    )
    concept_id = candidate.concept.id or _stable_id("concept", candidate.concept.label)
    stance, abstained = _agreement(candidate)
    span = _validated_span(record.content.text, candidate)
    validation = ValidationStatus.PROVISIONAL if span.exact else ValidationStatus.NEEDS_REVIEW
    agreement_value = candidate.agreement if candidate.agreement_status == "coded" else None
    agreement_status = candidate.agreement_status
    parliamentary = is_parliamentary_speech(record.source.model_dump())
    attribution_metadata: dict[str, Any] = {}
    if parliamentary:
        context = parliamentary_context(record)
        authoritative_id = speaker_id(record)
        authoritative_name = str(context["speaker_name"] or "")
        own = (
            candidate.attribution == "own"
            and bool(authoritative_id and authoritative_name)
            and person_label.casefold() == authoritative_name.casefold()
            and span.exact
            and not org_label
        )
        if own:
            actor_id, actor_label = authoritative_id, authoritative_name
        else:
            stance, abstained, agreement_value = Stance.UNKNOWN, True, None
            agreement_status = "abstain"
            validation = ValidationStatus.NEEDS_REVIEW
        attribution_metadata = {
            "parliamentary_speech": context,
            "attribution": candidate.attribution,
            "original_language_evidence": span.exact,
            "attribution_verified": False,
        }

    duplicate_key = "|".join(
        [
            _record_id(record),
            actor_id,
            concept_id,
            "true" if agreement_value is True else "false" if agreement_value is False else "null",
        ]
    )
    # The same speech/actor/concept/span retains its identity when a translation
    # or a revised run changes candidate ordering.
    identity = (
        duplicate_key
        + ":"
        + (f"{span.start_char}:{span.end_char}" if parliamentary and span.exact else str(index))
    )
    return DiscourseStatement(
        statement_id=f"dna:{hashlib.sha256(identity.encode()).hexdigest()[:20]}",
        source_url=record.source_url,
        source_record_id=_record_id(record),
        actor_id=actor_id,
        actor_name=actor_label,
        concept_id=concept_id,
        concept_label=candidate.concept.label,
        original_concept_wording=candidate.concept.original_text,
        proposition=candidate.concept.label,
        concept_type="issue_position",
        stance=stance,
        timestamp=record.source.created_at,
        evidence=span,
        platform=record.source.platform or None,
        language=record.source.language if parliamentary else None,
        person_id=actor_id if parliamentary and not abstained else None,
        person_name=actor_label if parliamentary and not abstained else None,
        coder_type="llm",
        coder_id_or_model=model,
        model_provider=model_provider,
        model_version=model,
        confidence=candidate.confidence,
        codebook_version=codebook_version,
        validation_status=validation,
        abstained=abstained,
        metadata={
            "dna_statement_type": "DNA Statement",
            "person": candidate.person.model_dump(mode="json") if candidate.person else None,
            "organization": (
                candidate.organization.model_dump(mode="json") if candidate.organization else None
            ),
            "agreement": agreement_value,
            "agreement_status": agreement_status,
            **attribution_metadata,
            "uncertainty_reason": candidate.uncertainty_reason,
            "concept_provisional": candidate.concept.provisional,
            "concept_mapping_confidence": candidate.concept.mapping_confidence,
            "duplicate_key": duplicate_key,
            "duplicate_policy": config.duplicate_policy,
            "notes": candidate.notes,
        },
        provenance={
            "analysis_method": "discourse_network_analysis",
            "prompt_version": config.prompt_version,
            **prompt_meta,
        },
    )


def _append_stage(record: CanonicalRecord, payload: dict[str, Any]) -> None:
    existing = record.intermediate.stage_outputs.get("dna_statement_coding")
    history = existing if isinstance(existing, list) else ([] if existing is None else [existing])
    history.append(payload)
    record.intermediate.stage_outputs["dna_statement_coding"] = history
