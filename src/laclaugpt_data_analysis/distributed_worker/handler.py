"""AI26 task handler and worker: canonical pipeline execution, failure diagnostics and infrastructure classification."""

from __future__ import annotations

import logging
import os
from dataclasses import replace
from typing import Any

from .. import roihu_profile, tiktok_pilot
from ..canonical_pipeline import run_canonical_pipeline
from ..codebooks import load_codebook
from ..config import Settings
from ..failure_diagnostics import describe_failure, format_failure, safe_finish_reason
from ..llm.base import (
    LLMEmptyResponseError,
    LLMTruncationError,
    ProviderError,
)
from ..llm.decision import OllamaDecisionProvider
from ..llm.ollama import (
    OllamaProvider,
    resolve_llm_host,
)
from ..provider_capacity import (
    CAPACITY_FAILURE_FIELD,
    capacity_reason,
    is_capacity_unavailable,
)
from ..stages.video import media_enabled
from ..staging import (
    MediaStager,
    ObjectUnavailableError,
)
from ..task_queue import (
    TaskEnvelope,
    TaskWorker,
)
from .handoff import (
    MongoCollectionHandoff,
    _analysis_context,
    _flatten_provenance,
    _publish_local_media_refs,
    build_media_stager,
)
from .manifest import AI26_MODEL, WorkerBinding, _load_project_config, exception_site
from .seeding import INFRASTRUCTURE_REFUND_LIMIT, _maybe_rearm_terminal_failure_for_higher_budget

logger = logging.getLogger(__name__)


class AI26Handler:
    def __init__(
        self,
        binding: WorkerBinding,
        settings: Settings,
        handoff: MongoCollectionHandoff,
        *,
        stager: MediaStager | None = None,
    ):
        self.binding = binding
        self.settings = settings
        self.handoff = handoff
        self.project_config = _load_project_config(binding.private_config)
        self.codebook = load_codebook(binding.codebook)
        # The model is chosen per request by run_canonical_pipeline, so the provider
        # takes the host only. Passing `model=` here is a TypeError.
        if os.environ.get("LACLAUGPT_LLM_MODE", "").strip() == "qwen-cloud":
            from ..strategies.providers import build_provider as _build_qwen_provider
            from ..strategies.settings import ProviderSettings

            _settings = ProviderSettings(
                kind="qwen_cloud",
                model=os.environ.get("LACLAUGPT_QWENCLOUD_MODEL", "qwen3.8-flash"),
                endpoint=os.environ.get("LACLAUGPT_QWENCLOUD_BASE_URL") or "",
            )
            self.provider = _build_qwen_provider(_settings)
        else:
            self.provider = OllamaProvider(host=resolve_llm_host() or None)
        # Staging is performed explicitly in __call__: the report feeds both provenance
        # and the local media references, and a retriable failure must abort the task.
        # It cannot be handed to PipelineContext — that model declares no stager field
        # and silently drops unknown keys, which would make staging a silent no-op.
        self.stager = None
        # Only declared PipelineContext fields belong here: an undeclared kwarg is
        # discarded without warning. `config_revision` and `codebook_revision` *are*
        # declared, and issue #459 is what happens when they are left empty on the
        # theory that a later stage would fill them: nothing filled them, so every
        # stored `model_runs[].codebook_revision` in the AI26 corpus is "" and no
        # record can say which codebook produced it.
        self.context = _analysis_context(binding, self.project_config, self.codebook)
        if (
            roihu_profile.enabled()
            and media_enabled(self.context)
            and settings.object_backend != "s3"
        ):
            raise ValueError("Roihu media processing requires Allas/S3")
        if media_enabled(self.context):
            self.stager = stager if stager is not None else build_media_stager(settings)

    def __call__(self, task: TaskEnvelope) -> dict[str, Any]:
        record = self.handoff.resolve(task.record_ref)
        if tiktok_pilot.pilot_run(task.run_id) != tiktok_pilot.is_pilot(record):
            raise ValueError("Pilot and normal records require separate run namespaces")
        tiktok_pilot.check_record(record, materialized=False)
        if roihu_profile.enabled():
            from ..modality_routing import build_modality_plan

            if build_modality_plan(record).declared_videos and (
                not media_enabled(self.context)
                or self.project_config.get("frame_analysis_enabled", True) is not True
                or self.project_config.get("video_analysis_enabled", True) is not True
            ):
                raise ValueError("video requires explicit Roihu frame and video opt-in")
        ledger = getattr(self.handoff, "relevance", None)
        if getattr(self.handoff, "step0_required", False):
            if ledger is None:
                raise RuntimeError("Step 0 enabled without a relevance ledger")
            decision = ledger.decide(
                task, record, OllamaDecisionProvider(os.environ.get("LACLAUGPT_STEP0_HOST", ""))
            )
            if decision["label"] == "non_relevant":
                return {"step_0_skipped": True}
        # Each record gets isolated project/context state. Analysis stages may update
        # provenance or nested configuration while processing; sharing those mutations
        # with subsequent records makes results order-dependent (EP24 #301 class).
        context = self.context.model_copy(deep=True)
        if self.stager is not None:
            # Materialise referenced objects before any multimodal model call. A
            # retriable failure aborts so the task retries instead of silently
            # producing a degraded scientific result.
            report = self.stager.stage_record(record)
            retriable = [item for item in report.staged if item.retriable]
            if retriable:
                raise ObjectUnavailableError(
                    "media staging failed (retriable): "
                    + ", ".join(f"{item.cache_key}:{item.reason}" for item in retriable)
                )
            _publish_local_media_refs(record, report)
            context = context.model_copy(
                update={
                    "provenance": {
                        **context.provenance,
                        **_flatten_provenance(report.provenance()),
                    }
                }
            )
        tiktok_pilot.check_record(record)
        if tiktok_pilot.is_pilot(record) and not all(
            self.project_config.get(key) is True
            for key in (
                "media_analysis_enabled",
                "frame_analysis_enabled",
                "video_analysis_enabled",
            )
        ):
            raise ValueError("Pilot requires explicit media, frame and video opt-ins")
        # In Qwen Cloud mode the request must name the Qwen model, not the local
        # Ollama pin: QwenCloudProvider forwards request.model verbatim.
        if os.environ.get("LACLAUGPT_LLM_MODE", "").strip() == "qwen-cloud":
            analysis_model = os.environ.get("LACLAUGPT_QWENCLOUD_MODEL", "qwen3.8-flash")
        else:
            analysis_model = roihu_profile.model_for("discourse", AI26_MODEL)
        analyzed = run_canonical_pipeline(
            record,
            provider=self.provider,
            context=context,
            codebook_entries=self.codebook.entries,
            model=analysis_model,
            project_profile="ai26",
            allow_cloud_fallback=False,
        )
        if roihu_profile.enabled() and media_enabled(context):
            for stage in ("ai26_frame", "ai26_video"):
                if any(
                    row.get("status") in {"failed", "missing_media"}
                    for row in analyzed.intermediate.stage_outputs.get(stage, [])
                ):
                    raise ProviderError(f"Roihu {stage} incomplete; not publishing partial result")
        if tiktok_pilot.is_pilot(record):
            for stage in ("ai26_frame", "ai26_video"):
                rows = analyzed.intermediate.stage_outputs.get(stage, [])
                if not rows or any(row.get("status") != "processed" for row in rows):
                    raise ProviderError(f"Pilot {stage} incomplete")
            for media in analyzed.content.media_references:
                media.local_ref = None
        return analyzed.model_dump(mode="json")


def _failure_diagnostics(exc: Exception) -> dict[str, Any]:
    """Extract structured-output evidence attached at the LLM boundary."""
    response_raw = getattr(exc, "response_raw", None)
    finish_reason = getattr(exc, "finish_reason", None)
    if response_raw is None and finish_reason is None:
        return {}
    diagnostics = {
        "response_raw": "" if response_raw is None else str(response_raw),
        "finish_reason": safe_finish_reason(finish_reason),
    }
    decode_details = getattr(exc, "decode_diagnostics", None)
    if isinstance(decode_details, dict):
        diagnostics.update(decode_details)
    if isinstance(exc, LLMTruncationError):
        diagnostics.update(
            {
                "terminal_reason": "unanalysable_within_budget",
                "output_budget_tokens": getattr(exc, "output_budget_tokens", 0),
                "required_output_tokens_lower_bound": getattr(
                    exc, "required_output_tokens_lower_bound", 0
                ),
                "generated_output_chars": getattr(
                    exc, "generated_output_chars", len(diagnostics["response_raw"])
                ),
            }
        )
    return diagnostics


class AI26TaskWorker(TaskWorker):
    """Task worker with explicit retry requeue so attempt counters actually advance."""

    def run_once(self, *, reclaim_idle_ms: int | None = None) -> str:
        """Execute one processing turn: reclaim work, run steps, record results.

        Returns the current task queue state as a compact string (queue depth
        snapshot). Tracks infrastructure failures in `_infrastructure_refunds`
        for audit (#414).
        """
        #: Per-run refund ledger for infrastructure failures (#414). Created lazily so the worker keeps
        #: its existing construction contract; one worker process is one run.
        if not hasattr(self, "_infrastructure_refunds"):
            self._infrastructure_refunds = {}
        self.last_failure_class: str | None = None
        self.last_resume_invalidated = 0
        self.last_provider_capacity_failure = False
        self.last_capacity_reason = ""
        quarantine_before = int(getattr(self.queue, "quarantined_count", 0))
        self.last_quarantined = 0
        claimed = None
        if reclaim_idle_ms is not None:
            claimed = self.queue.reclaim(min_idle_ms=reclaim_idle_ms)
        if claimed is None:
            claimed = self.queue.claim()
        self.last_quarantined = max(
            0,
            int(getattr(self.queue, "quarantined_count", 0)) - quarantine_before,
        )
        if claimed is None:
            return "idle"
        task = claimed.task
        if self.validator is not None:
            try:
                self.validator(task)
                if isinstance(self.handler, AI26Handler):
                    selected = self.handler.handoff.resolve(task.record_ref)
                    if tiktok_pilot.pilot_run(task.run_id) != tiktok_pilot.is_pilot(selected):
                        raise ValueError("Pilot queue route mismatch")
            except Exception as exc:
                # Validation failures are terminal for this immutable task envelope.
                # Persist and quarantine them immediately so a stale revision cannot
                # poison the head of either the fresh or reclaimed queue.
                self.last_failure_class = type(exc).__name__
                # #359: name the class, the reason and the stage. The provider's own message is
                # not copied: for a chat completion it can quote the request (our prompt) or the
                # upstream body (source text).
                error = format_failure(describe_failure(exc, stage=getattr(task, "task_type", "")))
                self.durable_store.write_failure(
                    task,
                    error,
                    self.provenance,
                    terminal=True,
                )
                self.queue.dead_letter(task, error)
                self.queue.ack(claimed.message_id)
                return "dead-letter"
        if isinstance(self.handler, AI26Handler):
            handoff = self.handler.handoff
            if getattr(handoff, "live_route", "") and not tiktok_pilot.pilot_run(task.run_id):
                if not handoff.live_task_eligible(task):
                    # No terminal failure or exclusion; the canonical source remains ready.
                    self.queue.ack(claimed.message_id)
                    return "duplicate"
        if self.has_current_result(task):
            self.queue.ack(claimed.message_id)
            return "duplicate"
        if self.durable_store.has_terminal_failure(task.idempotency_key):
            rearmed = _maybe_rearm_terminal_failure_for_higher_budget(
                self.durable_store, task.idempotency_key
            )
            if rearmed:
                logger.info(
                    "Automatically re-armed %s terminal truncation failure record(s) "
                    "for %s after structured-output ceiling increase",
                    rearmed,
                    task.idempotency_key,
                )
            if self.durable_store.has_terminal_failure(task.idempotency_key):
                self.queue.ack(claimed.message_id)
                return "duplicate"
        try:
            result = self.handler(task)
            if result.get("step_0_skipped") is True:
                # A durable exclusion already exists; never publish an analysis result.
                self.queue.ack(claimed.message_id)
                return "skipped"
            try:
                inserted = self.durable_store.write_result(
                    task,
                    result,
                    self.provenance,
                    fingerprint=self.generation_fingerprint,
                )
            except Exception as write_exc:
                # #515: report safe MongoDB diagnostic metadata; exception strings can
                # contain private source text or complete documents, so never print them.
                # #553: a class name and a code are not enough to find the failing write --
                # naming the last frame's module/function/line identifies the site without
                # quoting any message text.
                mongo_details = getattr(write_exc, "details", None)
                mongo_code = getattr(write_exc, "code", None)
                if isinstance(mongo_details, dict):
                    mongo_code = mongo_code or mongo_details.get("code")
                # #553: frame locations pinpoint the failing write site without
                # logging exception text, source records, connection strings or BSON.
                frames = []
                tb = write_exc.__traceback__
                while tb is not None:
                    frame = tb.tb_frame
                    frames.append(f"{frame.f_code.co_name}:{tb.tb_lineno}")
                    tb = tb.tb_next
                logger.error(
                    "AI26 result persistence failed: exception=%s mongo_code=%s site=%s "
                    "operation=write_result frames=%s; task remains retryable",
                    type(write_exc).__name__,
                    mongo_code,
                    exception_site(write_exc),
                    " > ".join(frames[-8:]),
                )
                raise
            self.queue.ack(claimed.message_id)
            return "completed" if inserted else "duplicate"
        except Exception as exc:
            self.last_failure_class = type(exc).__name__
            failure = describe_failure(exc, stage=getattr(task, "task_type", ""))
            error = format_failure(failure)
            infrastructure = is_infrastructure_failure(exc)
            # One classifier for the whole pipeline: the narrow substring missed `scheduler:`,
            # `model not loaded` and the 503 forms the same outage takes (#569).
            self.last_provider_capacity_failure = is_capacity_unavailable(exc)
            self.last_capacity_reason = capacity_reason(exc) or ""
            # A second length stop has already exhausted the structured call's
            # escalation. Replaying the same immutable task cannot help; require
            # explicit re-arm after changing the prompt/model/configuration.
            # An upstream 5xx is different: it is evidence about the provider, not
            # about the document, so it never spends the document's attempts (#414).
            terminal = isinstance(exc, LLMTruncationError) or (
                not infrastructure and task.attempt >= self.max_attempts
            )
            diagnostics = {
                **_failure_diagnostics(exc),
                # Structure that survives even when the provider returned no body at all:
                # without a reason code a 502 and a schema rejection look identical (#359).
                "error_class": failure["error_class"],
                "reason_code": failure["reason_code"],
                "stage": failure["stage"],
            }
            if failure.get("max_tokens") is not None:
                diagnostics["max_tokens"] = failure["max_tokens"]
            if failure.get("response_chars") is not None:
                diagnostics.setdefault("response_chars", failure["response_chars"])
            if infrastructure:
                diagnostics = {**diagnostics, "infrastructure": True}
            capacity = is_capacity_unavailable(exc)
            if capacity:
                # #569: the endpoint says it has no GPU. Re-publishing cannot help inside this cycle --
                # it would pay the scheduler timeout again -- and the document has done nothing wrong, so
                # the failure is marked and the task is left for a later seed pass, which defers it by
                # `backoff_minutes()` before trying again.
                diagnostics = {**diagnostics, "infrastructure": True, CAPACITY_FAILURE_FIELD: True}
            self.durable_store.write_failure(
                task,
                error,
                self.provenance,
                diagnostics=diagnostics,
                terminal=terminal,
            )
            if terminal:
                self.queue.dead_letter(task, error)
                self.queue.ack(claimed.message_id)
                return "dead-letter"
            if capacity:
                # Recorded on the failure so a later *cycle* can defer the task; the streak below only
                # reorders work inside one cycle.
                diagnostics = {**diagnostics, "infrastructure": True, CAPACITY_FAILURE_FIELD: True}
            if self.last_provider_capacity_failure:
                # Capacity failures are not document failures. Move to the stream tail
                # immediately, preserving the attempt and publishing before acknowledgement.
                self.queue.publish(task)
                self.queue.ack(claimed.message_id)
                return "retry"
            if infrastructure:
                refunded = self._infrastructure_refunds.get(task.idempotency_key, 0)
                if refunded >= INFRASTRUCTURE_REFUND_LIMIT:
                    # The provider is not coming back inside this cycle. Drop the
                    # message without spending an attempt: the handoff is still
                    # ready, so the next seed cycle publishes the task again.
                    logger.warning(
                        "provider failure left %s for the next seed cycle after %s refunds",
                        task.idempotency_key,
                        refunded,
                    )
                    self.queue.ack(claimed.message_id)
                    return "retry"
                self._infrastructure_refunds[task.idempotency_key] = refunded + 1
                retry_task = replace(task)
                retry_task.validate()
                self.queue.publish(retry_task)
                self.queue.ack(claimed.message_id)
                return "retry"
            retry_task = replace(task, attempt=task.attempt + 1)
            retry_task.validate()
            self.queue.publish(retry_task)
            self.queue.ack(claimed.message_id)
            return "retry"


#: Failures that say something about the provider, not about the document (#414). An upstream 5xx is
#: infrastructure: the same document may analyse perfectly once the endpoint is healthy, so it must not
#: consume the document's retry budget or reach terminal quarantine on its own. Truncation and empty
#: responses are excluded on purpose — those are properties of the generation, and replaying them
#: unchanged cannot help.
def is_infrastructure_failure(exc: BaseException) -> bool:
    return isinstance(exc, ProviderError) and not isinstance(
        exc, (LLMTruncationError, LLMEmptyResponseError)
    )
