"""The one execution path every analytical strategy shares.

A strategy supplies three things — a name and version, a scientific system prompt, and a Pydantic
output model — and this module does the rest identically for all of them:

1. refuse to run unless explicitly enabled and scoped to one project;
2. read eligible, *finished* core results for that project only;
3. build the bounded input (canonical text + the core's own summary) and its digest;
4. optionally add read-only graph context, recording disabled/unavailable honestly;
5. ask the configured model for the strategy's structured output, with a bounded retry on a
   transient provider failure;
6. reject any answer whose citations are not verbatim spans of what the model was shown;
7. write one provisional envelope with full provenance, idempotently;
8. keep going when a single record fails, and report exactly what failed.

Step 8 is the boundary that makes a strategy optional: a failed extension may not abort a run, mark a
completed core record as failed, or change anything the core wrote. Failures are recorded as their own
rows so the gap is visible instead of absent.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from ..llm.base import LLMProvider, TransientProviderError
from ..llm.structured_output import chat_structured
from .contract import (
    CodebookReference,
    EvidenceError,
    GraphContext,
    ModelReference,
    PromptReference,
    StrategyOutput,
    StrategyResultEnvelope,
    validate_evidence,
)
from .graphrag import retrieve
from .settings import StrategySettings
from .sources import (
    STAGE_SUMMARY,
    STAGE_TEXT,
    STAGE_TITLE,
    StrategyInput,
    iter_inputs,
)
from .store import StrategyStore


class StrategyRunError(RuntimeError):
    """The run cannot start at all (misconfiguration), as opposed to one record failing."""


@dataclass(frozen=True)
class StrategyDefinition:
    """What a strategy declares; everything else is shared behaviour.

    ``postprocess`` is the one strategy-specific hook: a pure function that fills fields the strategy
    computes *deterministically* from the model's extraction (network measures, graph projections). It
    runs after evidence validation, and its output replaces the model's value for those fields, so a
    model cannot supply a number that the arithmetic owns.
    """

    name: str
    version: str
    title: str
    prompt: str
    output_model: type[StrategyOutput]
    settings_path: Path
    codebook_path: Path
    postprocess: Callable[[StrategyOutput], StrategyOutput] | None = None

    def check(self, settings: StrategySettings) -> None:
        if settings.strategy and settings.strategy != self.name:
            raise StrategyRunError(
                f"settings configure {settings.strategy!r} but this entry point is {self.name!r}"
            )
        if not self.prompt.strip():
            raise StrategyRunError(f"{self.name} has an empty system prompt")


@dataclass
class RunReport:
    """What a run did, in numbers a researcher can read without opening the store."""

    strategy: str = ""
    status: str = "ok"
    dry_run: bool = False
    enabled: bool = False
    scanned: int = 0
    eligible: int = 0
    processed: int = 0
    written: int = 0
    duplicates: int = 0
    failed: int = 0
    skipped_short: int = 0
    failures: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "status": self.status,
            "dry_run": self.dry_run,
            "enabled": self.enabled,
            "scanned": self.scanned,
            "eligible": self.eligible,
            "processed": self.processed,
            "written": self.written,
            "duplicates": self.duplicates,
            "failed": self.failed,
            "skipped_short": self.skipped_short,
            "failures": list(self.failures),
        }


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _codebook_reference(path: Path) -> CodebookReference:
    if not path.is_file():
        return CodebookReference(path=str(path), sha256="", entries=0)
    import json

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = len(payload.get("entries") or []) if isinstance(payload, dict) else 0
    except (json.JSONDecodeError, OSError):
        entries = 0
    return CodebookReference(path=path.name, sha256=_file_sha256(path), entries=entries)


def _user_prompt(item: StrategyInput, graph_text: str) -> str:
    body = item.render()
    if graph_text.strip():
        body += (
            "\n\n[GRAPH CONTEXT — advisory retrieval, not evidence]\n"
            "Passages below were retrieved from the project graph. They may be cited only if the "
            "quotation also occurs in SOURCE / CONTENT.TEXT / CORE.ANALYSIS.SUMMARY above; otherwise "
            "treat them as background you cannot quote.\n\n" + graph_text.strip()
        )
    return body


def _envelope(
    *,
    definition: StrategyDefinition,
    settings: StrategySettings,
    item: StrategyInput,
    output: StrategyOutput | None,
    model: ModelReference,
    graph: GraphContext,
    status: Literal["provisional", "failed"] = "provisional",
    error: str = "",
) -> StrategyResultEnvelope:
    return StrategyResultEnvelope(
        project_id=settings.project_id,
        strategy=definition.name,
        strategy_version=definition.version,
        source_id=item.source_id,
        source_url=item.source_id,
        core_status=item.core_status,
        core_summary_present=STAGE_SUMMARY in item.stages,
        input_digest=item.input_digest,
        input_truncated=item.truncated,
        model=model,
        prompt=PromptReference(
            prompt_id=settings.prompt_id or f"strategy.{definition.name}.v1",
            sha256=hashlib.sha256(definition.prompt.encode("utf-8")).hexdigest(),
            chars=len(definition.prompt),
        ),
        codebook=_codebook_reference(definition.codebook_path),
        output_schema=f"{definition.name}-output/{definition.version}",
        graph_context=graph,
        status=status,
        error=error,
        output=output.model_dump(mode="json") if output is not None else {},
    )


def _call_model(
    *,
    provider: LLMProvider,
    definition: StrategyDefinition,
    settings: StrategySettings,
    user_prompt: str,
) -> tuple[StrategyOutput, ModelReference]:
    """One structured call with a bounded retry on transient provider failure only."""
    last: Exception | None = None
    for _attempt in range(1, settings.max_attempts + 1):
        try:
            output, response = chat_structured(
                provider,
                definition.output_model,
                model=settings.provider.model,
                system_prompt=definition.prompt,
                user_prompt=user_prompt,
                options={"temperature": 0.0},
                schema=definition.output_model.model_json_schema(),
                allow_cloud_fallback=settings.provider.allow_cloud_fallback,
            )
        except TransientProviderError as exc:
            last = exc
            continue
        provenance = response.provenance
        return output, ModelReference(
            requested_model=provenance.requested_model,
            actual_model=provenance.actual_model,
            actual_mode=provenance.actual_mode,
            endpoint=provenance.endpoint,
            fallback_used=provenance.fallback_used,
            attempts=provenance.attempts,
        )
    raise last or TransientProviderError("provider failed without an error")


def run(
    definition: StrategyDefinition,
    settings: StrategySettings,
    *,
    provider: LLMProvider | None = None,
    store: StrategyStore | None = None,
    documents: Iterable[Mapping[str, Any]] | None = None,
    limit: int | None = None,
    dry_run: bool = False,
    graph_rag_session: Any | None = None,
) -> RunReport:
    """Execute one strategy over the eligible records and return what happened."""
    definition.check(settings)
    report = RunReport(strategy=definition.name, dry_run=dry_run, enabled=settings.enabled)
    if not settings.enabled:
        # A disabled strategy performs no read, no call and no write: that is the whole promise of
        # being optional, and it is checked here rather than trusted to the caller's argv.
        report.status = "disabled"
        return report
    if documents is None and not settings.project_id:
        raise StrategyRunError("project_id is required")

    batch = settings.batch_size if limit is None else min(limit, settings.batch_size)
    source_documents = (
        list(documents) if documents is not None else _read_core_documents(settings, batch)
    )
    report.scanned = len(source_documents)
    inputs = list(
        iter_inputs(
            source_documents,
            project_id=settings.project_id,
            statuses=settings.core_statuses,
            min_text_chars=settings.min_text_chars,
            max_input_chars=settings.max_input_chars,
        )
    )
    report.eligible = len(inputs)
    report.skipped_short = max(0, report.scanned - report.eligible)
    if dry_run:
        report.status = "dry_run"
        return report

    if provider is None or store is None:
        raise StrategyRunError("a real run needs a provider and a store")
    for item in inputs[:batch]:
        _process_one(
            definition=definition,
            settings=settings,
            item=item,
            provider=provider,
            store=store,
            report=report,
            graph_rag_session=graph_rag_session,
        )
    report.status = "ok" if not report.failed else "partial"
    return report


def _read_core_documents(settings: StrategySettings, batch: int) -> list[dict[str, Any]]:
    import os

    from .sources import read_from_mongo

    uri = os.getenv("LACLAUGPT_MONGODB_URI") or os.getenv("LACLAUGPT_MONGO_URI") or ""
    if not uri:
        raise StrategyRunError("reading core results requires LACLAUGPT_MONGODB_URI")
    database = settings.storage.database or os.getenv("LACLAUGPT_MONGODB_DATABASE") or "laclaugpt"
    return read_from_mongo(
        uri=uri,
        database=database,
        project_id=settings.project_id,
        statuses=settings.core_statuses,
        scan_limit=max(settings.scan_limit, batch),
    )


def _process_one(
    *,
    definition: StrategyDefinition,
    settings: StrategySettings,
    item: StrategyInput,
    provider: LLMProvider,
    store: StrategyStore,
    report: RunReport,
    graph_rag_session: Any | None = None,
) -> None:
    """One record in isolation: its failure is recorded and the batch continues."""
    report.processed += 1
    graph = retrieve(
        settings,
        text=item.stages.get(STAGE_TEXT, ""),
        title=item.stages.get(STAGE_TITLE, ""),
        sdk_session=graph_rag_session,
    )
    try:
        if graph.required_but_unavailable:
            raise StrategyRunError("graph retrieval is required but did not answer")
        output, model = _call_model(
            provider=provider,
            definition=definition,
            settings=settings,
            user_prompt=_user_prompt(item, graph.rendered),
        )
        validate_evidence(output.evidence, source_id=item.source_id, stages=item.stages)
        if definition.postprocess is not None:
            # Deterministic fields are the strategy's arithmetic, not the model's opinion: the hook
            # runs after validation and replaces whatever the model wrote there.
            output = definition.postprocess(output)
    except EvidenceError:
        report.failed += 1
        report.failures.append({"source_id": item.source_id, "error": "EvidenceError"})
        _record_failure(definition, settings, item, graph, store, "EvidenceError", report)
        return
    except Exception as exc:  # noqa: BLE001 - one record may not abort the batch
        report.failed += 1
        report.failures.append({"source_id": item.source_id, "error": type(exc).__name__})
        _record_failure(definition, settings, item, graph, store, type(exc).__name__, report)
        return
    envelope = _envelope(
        definition=definition,
        settings=settings,
        item=item,
        output=output,
        model=model,
        graph=graph.context,
    )
    if store.save(envelope):
        report.written += 1
    else:
        report.duplicates += 1


def _record_failure(
    definition: StrategyDefinition,
    settings: StrategySettings,
    item: StrategyInput,
    graph: Any,
    store: StrategyStore,
    error_class: str,
    report: RunReport,
) -> None:
    """Store the failure as its own row, so a gap is visible rather than absent.

    Only the exception class is stored: a provider message can echo prompt text or a URL, and a
    stored failure row is not a place for either.
    """
    envelope = _envelope(
        definition=definition,
        settings=settings,
        item=item,
        output=None,
        model=ModelReference(requested_model=settings.provider.model),
        graph=graph.context if graph is not None else GraphContext(),
        status="failed",
        error=error_class,
    )
    if store.save(envelope):
        report.written += 1
    else:
        report.duplicates += 1
