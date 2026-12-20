"""Optional evidence-linked Discourse Network Analyzer statement coding.

The stage proposes DNA-compatible actor-concept statements from a CanonicalRecord while
reusing the repository's canonical DiscourseStatement. It is disabled by default and
keeps LLM output provisional for human review.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from .canonical import CanonicalRecord
from .codebooks import CodebookEntry
from .context_envelope import PromptEnvelope, build_prompt_envelope
from .discourse_network.models import DiscourseStatement, EvidenceSpan, Stance, ValidationStatus
from .llm.structured_output import chat_structured
from .parliamentary_speech import is_parliamentary_speech, parliamentary_context, speaker_id
from .prompt_library import load_prompt, prompt_provenance
from .social_semiotic import TaxonomyToleranceMixin

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .canonical_pipeline import PipelineContext


AgreementStatus = Literal["coded", "ambiguous", "not_applicable", "abstain"]
ConceptMode = Literal["codebook_or_provisional", "codebook_only", "open"]
DuplicatePolicy = Literal["preserve", "collapse_document_actor_concept_agreement"]


class DNAEntityCandidate(BaseModel):
    """An actor as the coder proposes it: a canonical id when one matched, otherwise only the surface label."""
    id: str | None = None
    label: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _normalise_label_alias(cls, value: Any) -> Any:
        """Map the unambiguous ``name`` alias onto the canonical ``label`` (#986).

        The schema says ``label``; models occasionally emit a speaker object with
        ``name`` instead. Accept the alias only where the mapping is deterministic:
        fill a missing/blank label from ``name``, collapse a matching pair, and reject
        a disagreeing pair rather than guessing. A missing or blank speaker is never
        fabricated - the statement-level speaker check still applies.
        """
        if not isinstance(value, Mapping) or "name" not in value:
            return value
        normalised = dict(value)
        name = normalised.pop("name")
        if name is None or (isinstance(name, str) and not name.strip()):
            return normalised
        if not isinstance(name, str):
            raise ValueError("speaker name must be text")
        label = normalised.get("label")
        if label is not None:
            if not isinstance(label, str):
                raise ValueError("speaker label must be text")
            if label.strip():
                if label.strip() != name.strip():
                    raise ValueError(
                        "DNA speaker label and name alias disagree; refusing to guess a speaker"
                    )
                return normalised
        normalised["label"] = name.strip()
        return normalised


class DNAConceptCandidate(BaseModel):
    """A concept as the coder proposes it, including the original surface text and whether the mapping to the canonical vocabulary is provisional."""
    id: str | None = None
    label: str
    original_text: str | None = None
    provisional: bool = False
    mapping_confidence: float | None = Field(default=None, ge=0, le=1)


class DNAStatementCandidate(TaxonomyToleranceMixin):
    """One actor-concept-agreement statement: the unit Discourse Network Analysis counts, with the evidence span that supports it."""
    person: DNAEntityCandidate | None = None
    organization: DNAEntityCandidate | None = None
    concept: DNAConceptCandidate
    agreement: bool | None = None
    agreement_status: AgreementStatus = "abstain"
    evidence_text: str
    start: int | None = Field(default=None, ge=0)
    stop: int | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0, le=1)
    uncertainty_reason: str | None = None
    notes: str | None = None
    attribution: Literal["own", "reported", "quoted", "unknown"] = "unknown"

    @model_validator(mode="after")
    def validate_actor_and_agreement(self) -> "DNAStatementCandidate":
        person = self.person.label.strip() if self.person and self.person.label else ""
        organisation = (
            self.organization.label.strip() if self.organization and self.organization.label else ""
        )
        if self.agreement_status == "coded" and self.agreement is None:
            raise ValueError("coded agreement requires true or false")
        if self.agreement_status != "coded" and self.agreement is not None:
            raise ValueError("non-coded agreement must be null")
        if not person and not organisation:
            raise PydanticCustomError(
                "dna_missing_speaker", "DNA statement requires a person or organization speaker"
            )
        return self


class DNAStatementBatch(BaseModel):
    """The coding output of one document: statements plus the reasons the coder abstained, tagged with the batch schema version."""
    schema_version: str = "dna-statement-coding-v1"
    statements: list[DNAStatementCandidate] = Field(default_factory=list)
    abstentions: list[str] = Field(default_factory=list)
    _original_indices: list[int] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def separate_missing_speakers(cls, value: Any, handler: Any) -> "DNAStatementBatch":
        """Only speaker absence can become an abstention. Preserve all other errors."""
        try:
            return handler(value)
        except ValidationError as exc:
            if not isinstance(value, dict) or not isinstance(value.get("statements"), list):
                raise
            missing = set()
            for error in exc.errors(include_input=False):
                loc = error["loc"]
                if error["type"] != "dna_missing_speaker" or len(loc) != 2 or loc[0] != "statements":
                    raise
                missing.add(loc[1])
            kept = [i for i in range(len(value["statements"])) if i not in missing]
            reasons = [f"statement {i + 1}: missing speaker" for i in sorted(missing)]
            batch = handler(
                {
                    **value,
                    "statements": [value["statements"][i] for i in kept],
                    "abstentions": [*value.get("abstentions", []), *reasons],
                }
            )
            # Statement IDs depend on the original one-based row position.
            batch._original_indices = [i + 1 for i in kept]
            return batch

    def indexed_statements(self):
        if self._original_indices:
            return zip(self._original_indices, self.statements, strict=True)
        return enumerate(self.statements, start=1)


class DNAStatementCodingConfig(BaseModel):
    """Project-level DNA statement coding configuration; disabled by default."""

    enabled: bool = False
    provider: str | None = None
    model: str | None = None
    prompt_version: str = "v1"
    concept_mode: ConceptMode = "codebook_or_provisional"
    require_binary_agreement: bool = False
    duplicate_policy: DuplicatePolicy = "preserve"
    include_prior_analysis: bool = True
    include_rag: bool = True
    include_periodic_context: bool = False


def dna_statement_coding_config(
    project_config: dict[str, Any] | None,
) -> DNAStatementCodingConfig:
    """Read DNA statement-coding configuration from a project config, accepting both ``analysis.dna_statement_coding`` and the older top-level key."""
    root = project_config or {}
    analysis = root.get("analysis") if isinstance(root.get("analysis"), dict) else {}
    raw = (
        analysis.get("dna_statement_coding")
        if isinstance(analysis.get("dna_statement_coding"), dict)
        else None
    )
    if raw is None and isinstance(root.get("dna_statement_coding"), dict):
        raw = root["dna_statement_coding"]
    return DNAStatementCodingConfig.model_validate(raw or {})


def dna_statement_coding_enabled(project_config: dict[str, Any] | None) -> bool:
    """Whether the project config enables DNA statement coding. Absent configuration means disabled."""
    return dna_statement_coding_config(project_config).enabled


def _memory_text(entries: list[CodebookEntry]) -> str:
    rows: list[str] = []
    for entry in entries:
        aliases = ", ".join(entry.aliases)
        rows.append(f"- {entry.kind}: {entry.label}" + (f" (aliases: {aliases})" if aliases else ""))
    return "\n".join(rows)


def _filtered_previous_analysis(record: CanonicalRecord) -> str:
    selected: dict[str, Any] = {}
    for name, value in record.intermediate.stage_outputs.items():
        folded = name.casefold()
        if name in {
            "preprocess",
            "preprocess_contract",
            "summary_preanalysis",
            "multimodal_synthesis",
            "castells_context",
            "discourse_analysis",
        } or "laclau" in folded:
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
        situational_context=(context.situational_context if config.include_periodic_context else ""),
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
    person_label = candidate.person.label.strip() if candidate.person and candidate.person.label else ""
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
            candidate.attribution == "own" and bool(authoritative_id and authoritative_name)
            and person_label.casefold() == authoritative_name.casefold()
            and span.exact and not org_label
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
    identity = duplicate_key + ":" + (
        f"{span.start_char}:{span.end_char}" if parliamentary and span.exact else str(index)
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


def run_optional_dna_statement_coding(
    record: CanonicalRecord,
    *,
    provider,
    context: "PipelineContext",
    codebook_entries: list[CodebookEntry] | None = None,
    model: str = "auto",
    allow_cloud_fallback: bool | None = None,
) -> list[DiscourseStatement] | None:
    """Run DNA coding only when enabled and persist provisional canonical statements."""
    config = dna_statement_coding_config(context.project_config)
    if not config.enabled:
        return None
    from .tiktok_pilot import check_record

    check_record(record)

    system_resource = load_prompt("dna.statement_coding_system", version=config.prompt_version)
    task_resource = load_prompt("dna.statement_coding", version=config.prompt_version)
    rendered_task = task_resource.render(
        concept_mode=config.concept_mode,
        require_binary_agreement=str(config.require_binary_agreement).lower(),
        duplicate_policy=config.duplicate_policy,
    )
    envelope = _build_envelope(
        record,
        context,
        config,
        codebook_entries or [],
        rendered_task.text,
    )
    selected_model = config.model or model
    try:
        batch, response = chat_structured(
            provider,
            DNAStatementBatch,
            model=selected_model,
            system_prompt=system_resource.text,
            user_prompt=envelope.render(),
            allow_cloud_fallback=allow_cloud_fallback,
        )
    except Exception as exc:
        # A failed retry produces no new statements. It must not leave the previous payload looking
        # like the current result, so the failure is recorded on the record before propagating
        # (upstream #410's rule, applied to AI26's optional stage -- issue #435).
        #
        # The error *class* is recorded, the message is not: ``write_research_bundle`` serialises the
        # whole record with ``model_dump_json``, and a Pydantic ValidationError message embeds the
        # offending input -- i.e. fragments of model output, and possibly quoted source text -- into a
        # researcher bundle that is meant to be privacy-safe. The class plus the truncation/validation
        # distinction is what an operator needs to act; the private text belongs in the server log.
        record.analysis.plugin_failures["dna_statement_coding"] = {
            "stage": "dna_statement_coding",
            "error": type(exc).__name__,
            "prompt_version": config.prompt_version,
            "result_preserved": bool(record.analysis.plugin_results.get("dna_statement_coding")),
        }
        logger.warning(
            "dna_statement_coding failed on %s: %s", record.source_url, type(exc).__name__
        )
        raise
    prompt_meta = prompt_provenance(system_resource, task_resource, rendered=rendered_task)
    actual_model = response.provenance.actual_model or selected_model
    statements = [
        _candidate_to_statement(
            record,
            candidate,
            index=index,
            config=config,
            model=actual_model,
            model_provider=response.provenance.actual_mode,
            codebook_version=context.codebook_revision or None,
            prompt_meta=prompt_meta,
        )
        for index, candidate in batch.indexed_statements()
    ]

    if is_parliamentary_speech(record.source.model_dump()):
        statements = list({statement.statement_id: statement for statement in statements}.values())

    if config.require_binary_agreement:
        statements = [statement for statement in statements if not statement.abstained]

    run_meta = {
        **response.provenance.to_dict(),
        "prompt_version": config.prompt_version,
        "stage": "dna_statement_coding",
        "schema_version": batch.schema_version,
        "config_revision": context.config_revision,
        "codebook_revision": context.codebook_revision,
        "context_revision": context.context_revision,
        "project_config_revision": context.project_config_revision,
        **prompt_meta,
    }
    proposal = {
        "schema_version": batch.schema_version,
        "statements": [statement.model_dump(mode="json") for statement in statements],
        "abstentions": batch.abstentions,
    }
    payload = {
        "created_at": datetime.now(UTC).isoformat(),
        "schema_version": batch.schema_version,
        "prompt_version": config.prompt_version,
        **prompt_meta,
        "context_provenance": envelope.provenance_snapshot(),
        "configuration": config.model_dump(mode="json"),
        "proposal": proposal,
        "model_run": run_meta,
    }
    _append_stage(record, payload)
    record.analysis.plugin_results["dna_statement_coding"] = payload
    record.analysis.model_runs.append(run_meta)
    return statements
