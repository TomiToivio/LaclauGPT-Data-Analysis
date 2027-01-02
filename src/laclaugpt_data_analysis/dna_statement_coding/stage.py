"""Optional DNA statement coding stage entry point: runs only when enabled, keeps LLM output provisional."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from ..canonical import CanonicalRecord
from ..codebooks import CodebookEntry
from ..discourse_network.models import DiscourseStatement
from ..llm.structured_output import chat_structured
from ..parliamentary_speech import is_parliamentary_speech
from ..prompt_library import load_prompt, prompt_provenance
from .coding import _append_stage, _build_envelope, _candidate_to_statement
from .config import dna_statement_coding_config
from .models import DNAStatementBatch

if TYPE_CHECKING:
    from ..canonical_pipeline import PipelineContext

logger = logging.getLogger(__name__)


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
    from ..tiktok_pilot import check_record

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
