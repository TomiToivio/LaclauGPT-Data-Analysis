"""AI26 distributed worker built on the generic task-queue contract.

Redis is coordination only, MongoDB owns durable canonical/result state, and the
existing canonical pipeline performs analysis. Private configuration and codebooks are
verified against a frozen run manifest before any task is processed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import logging
import os
import socket
import subprocess
import traceback
from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

from . import roihu_profile, tiktok_pilot
from .ai26_relevance import RelevanceLedger
from .ai26_taxonomy_telemetry import summarise_and_write
from .canonical import SCHEMA_VERSION, CanonicalRecord
from .canonical_pipeline import PipelineContext, run_canonical_pipeline
from .checksums import sha256_file
from .codebooks import load_codebook
from .config import Settings, load_settings
from .debug_mode import configure_logging
from .failure_diagnostics import describe_failure, format_failure, safe_finish_reason
from .live_scheduling import NEWEST_SORT, ModalityQueue, recent_query
from .llm.base import (
    LLMEmptyResponseError,
    LLMTruncationError,
    ProviderError,
    generation_fingerprint,
)
from .llm.decision import OllamaDecisionProvider
from .llm.ollama import (
    LLM_ENDPOINT_ENV_ALIAS,
    LLM_HOST_ENV,
    OllamaProvider,
    configured_llm_modes,
    resolve_llm_host,
)
from .llm.structured_output import effective_structured_options, structured_output_ceiling
from .phase1_laskin_runtime import load_ai26_runtime_policy
from .provider_capacity import (
    CAPACITY_FAILURE_FIELD,
    CAPACITY_OUTCOME,
    EXIT_PROVIDER_UNAVAILABLE,
    abort_after,
    backoff_minutes,
    capacity_reason,
    is_capacity_unavailable,
)
from .relevance_gate import RelevanceGate
from .schema_version import preserve_undeclared_source_keys
from .social_semiotic import drain_taxonomy_substitutions
from .stages.video import media_enabled
from .staging import (
    MediaStager,
    ObjectUnavailableError,
    StagingPolicy,
)
from .storage import artifact_store, mongo_client
from .task_queue import (
    DurableTaskStore,
    TaskEnvelope,
    TaskQueue,
    TaskWorker,
    durable_store_from_settings,
    redis_queue_from_settings,
)

logger = logging.getLogger(__name__)

AI26_MODEL = "gemma4:12b"

#: The prompt identity the worker's stages run under. It must match the default of
#: ``stages.runner.run_canonical_pipeline``; a changed prompt version invalidates resume.
# #458 / D6: bumped because the evidence instruction changed what the model is asked
# for. A run recorded as v1 was made under the paraphrase-tolerant instruction, so the
# two must never be pooled when evidence quality is measured.
AI26_PROMPT_VERSION = "canonical-pipeline-v2"


def exception_site(exc: BaseException) -> str:
    """Name where an exception was raised, without quoting its message.

    ``module.py:function:line`` is enough to find a failing write; exception text can carry
    private source material, so it is never logged (#515, #553).
    """
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return "unknown"
    frame = frames[-1]
    return f"{Path(frame.filename).name}:{frame.name}:{frame.lineno}"


def ai26_generation_fingerprint(
    *, model: str = AI26_MODEL, prompt_version: str = AI26_PROMPT_VERSION
) -> str:
    """Fingerprint of the generation settings this worker will actually use.

    Covers the model, the configured mode, every effective generation option (merged
    defaults plus the structured-output budgets, read from the environment) and the
    prompt version. Read-only and network-free: it never probes the endpoint.
    """
    configured = configured_llm_modes()
    mode = configured[0][1] if configured else "local"
    return generation_fingerprint(
        model=model,
        options=effective_structured_options(),
        mode=mode,
        prompt_version=prompt_version,
    )


def _sha256(path: Path) -> str:
    """Hash a frozen input file with the repository's shared checksum helper.

    Preserve this worker-local entry point for existing manifest-validation callers.
    """
    return sha256_file(path)


def _load_project_config(path: Path) -> dict[str, Any]:
    """Read the frozen private project configuration, failing closed on invalid input."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"private project config is unreadable or malformed: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError("private project config must be a JSON object")
    return payload


def _inside(root: Path, path: Path) -> Path:
    root = root.resolve()
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"private runtime file must be inside {root}") from exc
    if not resolved.is_file():
        raise ValueError(f"private runtime file does not exist: {resolved}")
    return resolved


def _runtime_public_git_sha() -> str:
    """Resolve the checked-out public code revision without leaking repository data."""
    explicit = os.environ.get("LACLAUGPT_PUBLIC_GIT_SHA", "").strip()
    if explicit:
        return explicit
    repo_root = Path(__file__).resolve().parents[2]
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(
            "cannot determine public Git SHA; set LACLAUGPT_PUBLIC_GIT_SHA explicitly"
        ) from exc
    sha = completed.stdout.strip()
    if not sha:
        raise ValueError("cannot determine public Git SHA")
    return sha


def collection_records_name(settings: Settings) -> str:
    """Collection's published Mongo handoff lives in the project ``records`` collection."""
    return settings.distributed_namespace.mongo_collection("records")


@dataclass(frozen=True, slots=True)
class FrozenRunManifest:
    project_id: str
    run_id: str
    schema_version: str
    config_sha256: str
    codebook_sha256: str
    model: str
    public_git_sha: str
    source_tree_sha256: str = ""
    # Which effective codebook produced the analysis, and what it was assembled
    # from. Absent in manifests frozen before issue #459; the layer list is then
    # empty and the merged identity still comes from the loaded codebook.
    codebook_fingerprint: str = ""
    codebook_id: str = ""
    codebook_version: str = ""
    codebook_layers: tuple[dict[str, Any], ...] = ()

    @classmethod
    def load(cls, path: str | Path) -> FrozenRunManifest:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in payload.items() if key in known})


_SOURCE_TREE_ROOTS = ("src",)
_SOURCE_TREE_SUFFIXES = (".py",)


def _source_tree_sha256(repo_root: Path | None = None) -> str:
    root = repo_root or Path(__file__).resolve().parents[2]
    digest = hashlib.sha256()
    files: list[Path] = []
    for top in _SOURCE_TREE_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_file() and path.suffix in _SOURCE_TREE_SUFFIXES:
                files.append(path)
    for path in sorted(files, key=lambda item: item.as_posix()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class WorkerBinding:
    manifest: FrozenRunManifest
    manifest_path: Path
    private_config: Path
    codebook: Path
    worker_id: str

    @classmethod
    def build(
        cls,
        *,
        manifest_path: str | Path,
        private_root: str | Path,
        private_config: str | Path,
        codebook: str | Path,
        worker_id: str | None = None,
    ) -> WorkerBinding:
        root = Path(private_root)
        if not root.exists() or not root.is_dir():
            raise ValueError("LACLAUGPT_PRIVATE_CONFIG_DIR must name an existing directory")
        manifest_file = _inside(root, Path(manifest_path))
        config_path = _inside(root, Path(private_config))
        codebook_path = _inside(root, Path(codebook))
        manifest = FrozenRunManifest.load(manifest_file)
        binding = cls(
            manifest=manifest,
            manifest_path=manifest_file,
            private_config=config_path,
            codebook=codebook_path,
            worker_id=worker_id or f"{socket.gethostname()}-{os.getpid()}",
        )
        binding.validate_files()
        return binding

    def validate_files(self) -> None:
        manifest = self.manifest
        if manifest.project_id != "ai26":
            raise ValueError("AI26 integration worker requires project_id=ai26")
        if manifest.schema_version != SCHEMA_VERSION:
            raise ValueError(
                f"schema mismatch: manifest={manifest.schema_version} runtime={SCHEMA_VERSION}"
            )
        roihu_profile.validate_run(manifest.run_id)
        # In QWENCLOUD/external-LLM mode the manifest model differs from the local pin.
        _qwen_cloud = os.environ.get("LACLAUGPT_LLM_ALLOW_QWENCLOUD", "0") == "1" or \
                      os.environ.get("LACLAUGPT_LLM_MODE", "") == "qwen-cloud"
        if not _qwen_cloud:
            expected_model = roihu_profile.model_for("discourse", AI26_MODEL)
            if manifest.model != expected_model:
                raise ValueError(f"AI26 distributed test requires model {expected_model}")
        if _sha256(self.private_config) != manifest.config_sha256:
            raise ValueError("private config hash does not match frozen run manifest")
        if _sha256(self.codebook) != manifest.codebook_sha256:
            raise ValueError("codebook hash does not match frozen run manifest")

    def validate_runtime_code(self) -> None:
        frozen_tree = (self.manifest.source_tree_sha256 or "").strip()
        if frozen_tree:
            runtime_tree = _source_tree_sha256()
            if runtime_tree == frozen_tree:
                return
            raise ValueError(
                "analysed source tree has changed since the run was frozen: "
                f"manifest={frozen_tree} runtime={runtime_tree}. "
                "Re-freeze the run with laclaugpt-freeze-ai26 before analysing."
            )
        runtime_sha = _runtime_public_git_sha()
        if runtime_sha != self.manifest.public_git_sha:
            raise ValueError(
                "public Git SHA does not match frozen run manifest: "
                f"manifest={self.manifest.public_git_sha} runtime={runtime_sha}. "
                "Re-freeze the run with laclaugpt-freeze-ai26 before analysing."
            )

    def validate_task(self, task: TaskEnvelope) -> None:
        manifest = self.manifest
        checks = {
            "project_id": (task.project_id, manifest.project_id),
            "run_id": (task.run_id, manifest.run_id),
            "schema_version": (task.schema_version, manifest.schema_version),
            "config_revision": (task.config_revision, manifest.config_sha256),
            "codebook_revision": (task.codebook_revision, manifest.codebook_sha256),
        }
        mismatches = [name for name, pair in checks.items() if pair[0] != pair[1]]
        if mismatches:
            raise ValueError("task/run manifest mismatch: " + ", ".join(mismatches))
        if task.task_type != "analyze-record":
            raise ValueError(f"unsupported task type: {task.task_type}")

    def task_from_handoff(self, handoff: dict[str, Any]) -> TaskEnvelope:
        if str(handoff.get("status") or "") != "ready":
            raise ValueError("only ready Collection handoffs may be queued")
        source_url = str(handoff.get("source_url") or "")
        handoff_key = str(handoff.get("handoff_key") or "")
        # Collection run_id identifies the ingestion/capture run, not the frozen
        # analysis run. Task identity is always assigned from the analysis manifest.
        # Existing browser captures must not be mutated to make them seedable.
        if not source_url or not handoff_key:
            raise ValueError("ready handoff needs source_url and handoff_key")
        task = TaskEnvelope(
            task_id=f"analysis:{handoff_key}",
            idempotency_key=handoff_key,
            project_id=self.manifest.project_id,
            run_id=self.manifest.run_id,
            task_type="analyze-record",
            record_ref=source_url,
            schema_version=self.manifest.schema_version,
            config_revision=self.manifest.config_sha256,
            codebook_revision=self.manifest.codebook_sha256,
        )
        task.validate()
        return task

    def provenance(self) -> dict[str, str]:
        manifest = self.manifest
        return {
            "run_id": manifest.run_id,
            "worker_id": self.worker_id,
            "model": manifest.model,
            "public_git_sha": manifest.public_git_sha,
            "schema_version": manifest.schema_version,
            "config_sha256": manifest.config_sha256,
            "codebook_sha256": manifest.codebook_sha256,
        }


def enforce_local_model(manifest: FrozenRunManifest) -> None:
    """Refuse to start a worker that cannot honestly serve every task.

    These checks run before the first claim, so a misconfigured worker exits without
    taking work it cannot finish. The provider dependency is one of them: without the
    ``ollama`` package every call raises lazily *after* the task has been claimed, which
    turns one configuration error into a claimed-then-failed task (issue #372, upstream
    #292/#293: the preflight must name the missing dependency, not discover it mid-run).
    """
    roihu_profile.validate_run(manifest.run_id)
    # Explicit Qwen Cloud override — bypasses all local-mode checks
    qwencloud_flag = os.environ.get("LACLAUGPT_LLM_ALLOW_QWENCLOUD", "").strip().casefold()
    if qwencloud_flag in {"1", "true", "yes", "on"}:
        api_key = os.environ.get("LACLAUGPT_QWENCLOUD_API_KEY") or os.environ.get("DASHSCOPE_API_KEY", "")
        if not api_key:
            raise ValueError("Qwen Cloud mode requires LACLAUGPT_QWENCLOUD_API_KEY or DASHSCOPE_API_KEY")
        base_url = os.environ.get("LACLAUGPT_QWENCLOUD_BASE_URL") or os.environ.get("DASHSCOPE_BASE_URL", "")
        if not base_url:
            raise ValueError("Qwen Cloud mode requires LACLAUGPT_QWENCLOUD_BASE_URL or DASHSCOPE_BASE_URL")
        model = os.environ.get("LACLAUGPT_QWENCLOUD_MODEL", "qwen3.8-flash")
        os.environ["LLM_MODE"] = "external"
        os.environ["LACLAUGPT_LLM_MODE"] = "qwen-cloud"
        os.environ["LACLAUGPT_LLM_MODEL"] = model
        os.environ["LLM_ALLOW_CLOUD_FALLBACK"] = "0"
        return  # Skip remaining local-mode enforcement
    expected_model = roihu_profile.model_for("discourse", AI26_MODEL)
    if manifest.model != expected_model:
        raise ValueError(f"AI26 distributed test requires model {expected_model}")
    if importlib.util.find_spec("ollama") is None:
        raise ValueError(
            "the ollama package is required for the AI26 worker; "
            "install it with pip install -e '.[ollama]' before claiming tasks"
        )
    for name, mode in configured_llm_modes():
        if mode != "local":
            raise ValueError(
                f"AI26 distributed test forbids cloud/external Ollama mode: {name}={mode}"
            )
    fallback = os.environ.get("LLM_ALLOW_CLOUD_FALLBACK", "").strip().casefold()
    if fallback in {"1", "true", "yes", "on"}:
        raise ValueError("AI26 distributed test forbids cloud fallback")
    configured_model = (
        os.environ.get("LACLAUGPT_LLM_MODEL")
        or os.environ.get("LACLAUGPT_OLLAMA_MODEL")
        or os.environ.get("OLLAMA_MODEL")
        or expected_model
    )
    if configured_model != expected_model:
        raise ValueError(f"configured Ollama model must be {expected_model}")
    os.environ["LLM_MODE"] = "local"
    os.environ["LACLAUGPT_LLM_MODE"] = "local-ollama"
    os.environ["LLM_ALLOW_CLOUD_FALLBACK"] = "0"
    os.environ["LACLAUGPT_LLM_MODEL"] = expected_model
    os.environ["LACLAUGPT_OLLAMA_MODEL"] = expected_model
    endpoint = os.environ.get(LLM_ENDPOINT_ENV_ALIAS, "").strip()
    if endpoint and not os.environ.get(LLM_HOST_ENV, "").strip():
        os.environ[LLM_HOST_ENV] = endpoint


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(f"LACLAUGPT_{name}", "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default



def build_media_stager(settings: Settings) -> MediaStager | None:
    if settings.object_backend != "s3":
        return None
    cache_raw = os.environ.get("LACLAUGPT_STAGING_MAX_CACHE_BYTES", "").strip()
    age_raw = os.environ.get("LACLAUGPT_STAGING_MAX_AGE_SECONDS", "").strip()
    max_cache = int(cache_raw) if cache_raw else 8 * 1024**3
    max_age = int(age_raw) if age_raw else 14 * 24 * 3600
    if max_cache == 0 and max_age == 0:
        max_cache = None
    return MediaStager(
        artifact_store(settings),
        settings.data_path("cache", "media-staging"),
        policy=StagingPolicy(
            max_cache_bytes=max_cache,
            max_object_bytes=_int_env("STAGING_MAX_OBJECT_BYTES", 512 * 1024**2),
            max_age_seconds=max_age,
        ),
        project_id=settings.project_id,
    )


def ready_handoff_query(
    *,
    project_id: str,
    run_id: str | None = None,
    not_before: str | None = None,
    platform: str | None = None,
    before: str | None = None,
    exclude_platforms: Sequence[str] | None = None,
    step0_required: bool = False,
    collection_id: str | None = None,
    min_text_chars: int = 0,
) -> dict[str, Any]:
    """Build the canonical Collection -> Analysis handoff query.

    Study date boundaries come from the Phase 1 protocol profile. Keeping this
    helper pure makes the boundary contract testable without a live MongoDB.

    ``run_id`` is accepted and deliberately not used as a filter: it is the producer's capture run, not the
    analysis run (#407). ``platform`` is an opt-in scoped backfill, because source_priority places an entire
    stratum last — the 1,172 ready X records sit behind 2,652 higher-priority ones.

    ``exclude_platforms`` is the mirror image and exists because of #433: the oldest-first backfill walk
    spends its reserved slice at the very front of the frame, and the closed X stratum reaches further
    back than every live strata, so 29 of 30 backfill completions were X while the non-X tail grew. It is
    opt-in and empty by default, so nothing changes until a caller asks for it.

    ``collection_id`` is the collection boundary (#899): ``project_id`` is shared, so a scoped or test
    collection can sit beside the production one and satisfy every other condition. Measured on 2026-12-11,
    ``ai26`` held 34,608 records and ``ai26_tiktok_multimodal_test`` held 40 — of which 11 were ``ready``,
    over 300 characters and therefore eligible for production analysis. The unique index
    ``routing_source_unique`` is ``(project_id, collection_id, source_url)``, i.e. the schema already treats
    the collection as part of identity while this query ignored it. Opt-in and unset by default so no
    caller's selection changes silently.
    """
    query: dict[str, Any] = {
        "project_id": project_id,
        "handoff.status": "ready",
        # Do not filter handoff.run_id: it is a producer/capture provenance id.
        # Project, readiness and publication floor define the eligible corpus.
    }
    if project_id == "ai26" and min_text_chars > 0:
        query["content.text"] = {"$type": "string"}
        safe_text = {
            "$cond": [
                {"$eq": [{"$type": "$content.text"}, "string"]},
                "$content.text",
                "",
            ]
        }
        query["$expr"] = {"$gte": [{"$strLenCP": safe_text}, min_text_chars]}
    scoped_collection = str(collection_id).strip() if collection_id else ""
    if scoped_collection:
        # #899: a test collection shares project_id, so only this field separates it from the corpus.
        query["collection_id"] = scoped_collection
    # Step 0 is evaluated by the handler before analysis, using the revision-keyed
    # sidecar. Filtering raw records here would prevent undecided items ever reaching it.
    # Keep the argument for callers using the old query signature.
    if not_before or before:
        if not_before and before and before <= not_before:
            raise ValueError("HANDOFF_BEFORE must be later than the Phase 1 date floor")
        bounds: dict[str, Any] = {}
        if not_before:
            bounds["$gt"] = not_before
        if before:
            bounds["$lt"] = before
        query["handoff.published_at"] = bounds
    excluded = [str(name).strip() for name in (exclude_platforms or []) if str(name).strip()]
    platform_condition: Any = None
    if platform:
        # Scoped backfill: source_priority puts an entire stratum last, so without this a bounded cycle
        # cannot reach the platform it is meant to repair.
        platform_condition = platform
    if excluded:
        # #433: keep the reserved slice out of a stratum that is already closed, without asking the
        # caller to enumerate every live platform.
        platform_condition = (
            {"$nin": excluded}
            if platform_condition is None
            else {"$in": [platform_condition], "$nin": excluded}
        )
    if platform_condition is not None:
        query["source.platform"] = platform_condition
    return query


def _positive_int(value: object, *, default: int = 0) -> int:
    """Parse a non-negative integer from configuration, treating junk as "disabled".

    A malformed window must not silently widen the frame; failing to the default (0 = no window) is
    the conservative choice, and the caller logs the effective value at start-up.
    """
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


class MongoCollectionHandoff:
    def __init__(self, settings: Settings, *, not_before: str | None = None):
        if not settings.mongo_url:
            raise ValueError("MongoDB is required for the AI26 distributed worker")
        self.collection = mongo_client(settings.mongo_url)[settings.mongo_database][
            collection_records_name(settings)
        ]
        self.project_id = settings.project_id
        self.not_before = not_before
        self.live_route = os.environ.get("LACLAUGPT_AI26_LIVE_ROUTE", "")
        if self.live_route == "legacy":
            self.live_route = ""
        if self.live_route not in {"", "text", "video-first"}:
            raise ValueError("invalid AI26 live route")
        #: Optional scoped backfill (LACLAUGPT_HANDOFF_PLATFORM). See ready_handoff_query.
        self.platform = getattr(settings, "handoff_platform", None)
        self.before = getattr(settings, "handoff_before", None)
        # Issue #775 (owner decision, 2026-12-08): claim the most recent publication first, so the
        # pipeline behaves like real-time processing instead of draining a backlog stratum by stratum.
        # ``priority`` keeps the pre-#775 order for rollback: it sorts by source_priority first, which
        # is what left 8,006 ready X records behind 4,885 unread documents of other strata.
        self.claim_order = str(
            getattr(settings, "claim_order", None) or os.environ.get("LACLAUGPT_CLAIM_ORDER", "priority")
        ).strip().casefold()
        #: 0 disables the window. Issue #775: do not process posts older than a week when the backlog
        #: is large; the number is a deployment decision, so it is configuration rather than a constant.
        #: Video-capable hosts claim everything; text-only hosts refuse media work (#775).
        self.media_capability = str(
            getattr(settings, "media_capability", None)
            or os.environ.get("LACLAUGPT_MEDIA_CAPABILITY", "video")
        ).strip().casefold()
        self.max_age_days = _positive_int(
            getattr(settings, "claim_max_age_days", None)
            if getattr(settings, "claim_max_age_days", None) is not None
            else os.environ.get("LACLAUGPT_CLAIM_MAX_AGE_DAYS")
        )
        self.min_text_chars = _positive_int(getattr(settings, "claim_min_text_chars", 0))
        #: #302: platforms this host must never claim. A comma list, normalised to lower case so
        #: ``TikTok`` and ``tiktok`` are one platform — the platform field is written by several collectors.
        raw_excluded = (
            getattr(settings, "claim_exclude_platforms", None)
            or os.environ.get("LACLAUGPT_CLAIM_EXCLUDE_PLATFORMS", "")
            or ""
        )
        self.claim_exclude_platforms = tuple(
            sorted({part.strip().casefold() for part in str(raw_excluded).split(",") if part.strip()})
        )
        # Issue #597: Step 0 must be enforced on every execution path, so the switch lives on the
        # handoff source and not in one caller. Off by default: it is enabled per deployment.
        self.step0_required = str(
            os.environ.get("LACLAUGPT_STEP0_REQUIRED", "")
        ).strip().casefold() in {
            "1",
            "true",
            "yes",
            "on",
        }
        # Issue #899: production analysis must not claim documents from a sibling
        # collection that shares the project id (e.g. ai26_tiktok_multimodal_test).
        # Opt-in per deployment: unset keeps the historical unscoped behaviour; the
        # Laskin wrapper (run_ai26_laskin.sh) defaults it to the production id.
        self.collection_id = (
            os.environ.get("LACLAUGPT_COLLECTION_ID", "") or ""
        ).strip() or None
        if self.step0_required:
            # Activation is a deployment decision, but it must not start on a host that cannot
            # decide every record. The preflight checks the catalogue and the typed endpoint
            # without loading the model; a failure here leaves the worker stopped rather than
            # letting it silently skip or exclude records.
            RelevanceGate().ensure_available()

        self.relevance = None
        if self.step0_required:
            self.relevance = RelevanceLedger(
                mongo_client(settings.mongo_url)[settings.mongo_database][
                    settings.distributed_namespace.mongo_collection("relevance_decisions")
                ]
            )

    def resolve(self, source_url: str) -> CanonicalRecord:
        query = {"project_id": self.project_id, "source_url": source_url}
        run_id = os.environ.get("LACLAUGPT_RUN_ID", "")
        if tiktok_pilot.pilot_run(run_id):
            query["collection_id"] = tiktok_pilot.SAMPLE
        row = self.collection.find_one(query)
        if row is None:
            raise KeyError(f"canonical source not found: {source_url}")
        clean = {key: value for key, value in row.items() if key in CanonicalRecord.model_fields}
        envelope = row.get("handoff") or {}
        if envelope.get("collection_id") == tiktok_pilot.SAMPLE or row.get("collection_id") == tiktok_pilot.SAMPLE:
            clean.setdefault("source", {}).setdefault("extensions", {})["collection_id"] = tiktok_pilot.SAMPLE
            if envelope.get("status") != "ready" or envelope.get("reason") != "media_ready":
                raise ValueError("Pilot handoff is not media-ready")
        # A producer may stamp provenance on ``source`` that this model does not declare
        # (Collection publishes source as an open object). Folding it into
        # ``source.extensions`` keeps the declared fields strict and the record loadable
        # instead of terminally rejecting it at seed (#426, the loader half of #352).
        record = CanonicalRecord.model_validate(preserve_undeclared_source_keys(clean))
        tiktok_pilot.check_record(record, materialized=False)
        return record

    def live_task_route(self, task: TaskEnvelope) -> str:
        record = self.resolve(task.record_ref)
        # Existing stream name is retained for compatibility, but images and
        # audio must not disappear from the multimodal queue.
        return "video" if record.content.media_references else "text"

    def live_task_eligible(self, task: TaskEnvelope) -> bool:
        route = self.live_task_route(task)
        if route == "unsupported" or (self.live_route == "text" and route == "video"):
            return False
        return self.collection.find_one(
            recent_query(
                tiktok_pilot.scoped_query({
                    **ready_handoff_query(
                        project_id=self.project_id, not_before=self.not_before,
                        platform=self.platform, before=self.before,
                        collection_id=getattr(self, "collection_id", None),
                        min_text_chars=getattr(self, "min_text_chars", 0),
                    ),
                    "source_url": task.record_ref, "handoff.handoff_key": task.idempotency_key,
                }, task.run_id),
                now=datetime.now(timezone.utc), route=route,
            ),
            {"_id": 1},
        ) is not None

    def ready_handoffs(
        self, run_id: str, *, limit: int, offset: int = 0, platform: str | None = None
    ) -> list[dict[str, Any]]:
        if limit < 1:
            return []
        platform = self.platform if platform is None else platform
        query = tiktok_pilot.scoped_query(ready_handoff_query(
            project_id=self.project_id,
            run_id=run_id,
            not_before=self.not_before,
            platform=platform,
            before=self.before,
            # A handoff built with `__new__` (the backfill tests do this to supply a fake
            # collection) never ran __init__, so the attribute may be absent; the default has
            # to match __init__'s, which is off unless the deployment asked for the gate.
            step0_required=getattr(self, "step0_required", False),
            collection_id=getattr(self, "collection_id", None),
            min_text_chars=getattr(self, "min_text_chars", 0),
        ), run_id)
        if str(getattr(self, "media_capability", "video")) == "text":
            # #775: a text-only host must not claim media work. The exclusion is on the handoff reason
            # rather than on the record's platform, because the same platform yields both, and because
            # an excluded document must stay in the frame for a video-capable host to collect — it is
            # skipped here, never consumed or marked.
            query["handoff.reason"] = {"$ne": "media_ready"}
        max_age_days = _positive_int(getattr(self, "max_age_days", 0))
        if max_age_days:
            # ``handoff.published_at`` is an ISO-8601 UTC string across the whole ready frame
            # (measured 2026-12-08: 15,472 of 15,472 ready records), so a lexicographic bound is
            # correct and needs no index change. A record without the field is outside the window:
            # it cannot be shown to be recent.
            cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime(
                "%Y-%m-%dT%H:%M:%S+00:00"
            )
            published = dict(query.get("handoff.published_at") or {})
            published["$gte"] = cutoff
            query["handoff.published_at"] = published
        excluded_platforms = tuple(getattr(self, "claim_exclude_platforms", ()) or ())
        if excluded_platforms:
            # #302: a platform this host must not claim is excluded here, at the query, so it is never
            # claimed and then skipped. Merged with any platform constraint already present rather than
            # overwriting it, because a scoped backfill sets `source.platform` too. Sorted so the query is
            # byte-identical across runs and a log diff means a real change.
            excluded_list = sorted(excluded_platforms)
            existing = query.get("source.platform")
            if existing is None:
                query["source.platform"] = {"$nin": excluded_list}
            elif isinstance(existing, str):
                query["source.platform"] = {"$in": [existing], "$nin": excluded_list}
            else:
                query["source.platform"] = {**existing, "$nin": excluded_list}
        if str(getattr(self, "claim_order", "priority")) == "published_desc":
            # Recency is the primary key (#775): the newest document anywhere in the frame goes
            # first, whatever its stratum. source_priority survives only as a tie-break so two posts
            # with the same timestamp keep a deterministic order.
            order = [
                ("handoff.published_at", -1),
                ("handoff.source_priority", 1),
                ("source_url", 1),
            ]
        else:
            order = [
                ("handoff.source_priority", 1),
                ("handoff.published_at", 1 if self.before else -1),
                ("source_url", 1),
            ]
        cursor = (
            self.collection.find(query, {"handoff": 1, "_id": 0})
            .sort(order)
            .skip(max(offset, 0))
            .limit(limit)
        )
        return [dict(row.get("handoff") or {}) for row in cursor]

    def oldest_ready_handoffs(
        self,
        run_id: str,
        *,
        limit: int,
        offset: int = 0,
        platform: str | None = None,
        exclude_platforms: Sequence[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Ready handoffs in publication order, oldest first (#429).

        The priority-ordered frame is right for keeping the live tiers fresh, and wrong as the *only*
        order: `(source_priority, published_at DESC)` puts the never-analysed tail of a platform at
        the far end of its tier, and the seeding walk stops once the cycle's budget is spent. On
        2026-11-11 that left 416 non-X documents unanalysed for weeks — 307 of them Bluesky, 295
        published in October — while 10 slots were consumed inside the P1 tier every cycle.

        This reader walks the same boundary the other way, so the oldest waiting document is
        reachable in a bounded number of cycles instead of never.

        ``exclude_platforms`` (issue #433) keeps the walk out of a stratum that is already closed. The
        X capture stopped on 2026-10-26, so the X stratum reaches further back in publication time than
        every live stratum; without an exclusion the reserved slice is spent on X documents that can
        never be refreshed while the non-X tail it was created for keeps growing.
        """
        if limit < 1:
            return []
        platform = self.platform if platform is None else platform
        excluded = {
            *(str(name).strip().casefold() for name in (exclude_platforms or ()) if str(name).strip()),
            *(getattr(self, "claim_exclude_platforms", ()) or ()),
        }
        cursor = (
            self.collection.find(
                tiktok_pilot.scoped_query(ready_handoff_query(
                    project_id=self.project_id,
                    run_id=run_id,
                    not_before=self.not_before,
                    platform=platform,
                    exclude_platforms=sorted(excluded),
                    step0_required=getattr(self, "step0_required", False),
                    collection_id=getattr(self, "collection_id", None),
                    min_text_chars=getattr(self, "min_text_chars", 0),
                ), run_id),
                {"handoff": 1, "_id": 0},
            )
            .sort(
                [
                    ("handoff.published_at", 1),
                    ("source_url", 1),
                ]
            )
            .skip(max(offset, 0))
            .limit(limit)
        )
        return [dict(row.get("handoff") or {}) for row in cursor]


def _flatten_provenance(payload: Any) -> dict[str, list[str]]:
    """Flatten a rich provenance mapping into ``dict[str, list[str]]``.

    ``PipelineContext.provenance`` accepts only lists of strings, while the staging
    report nests structures. Each top-level key becomes a list of rendered values, so
    no information is dropped and the value stays inside the declared contract.
    """

    def render(value: Any) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, bool | int | float) or value is None:
            return str(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)

    flattened: dict[str, list[str]] = {}
    for key, value in dict(payload or {}).items():
        if isinstance(value, list | tuple):
            flattened[str(key)] = [render(item) for item in value]
        else:
            flattened[str(key)] = [render(value)]
    return flattened


def _publish_local_media_refs(record: Any, report: Any) -> None:
    """Point frames/media at staged local files so the multimodal adapter can attach them.

    A staged path is local runtime state: it is written to the transient frame or media
    reference only, never into canonical source identity.
    """
    by_ref = {item.ref: item for item in report.staged if item.local_available}
    if not by_ref:
        return
    for frame in getattr(record.content, "frames", []) or []:
        ref = getattr(frame, "media_ref", None)
        if ref and ref in by_ref:
            frame.media_ref = str(by_ref[ref].path)
    for media in getattr(record.content, "media_references", []) or []:
        ref = getattr(media, "object_ref", None)
        if ref and ref in by_ref:
            media.local_ref = str(by_ref[ref].path)


def _codebook_identity(codebook: Any) -> dict[str, list[str]]:
    """Which codebook is in force, by identity rather than by hash alone (#459).

    The manifest carries a codebook digest, which answers "did it change?" but not
    "which codebook was it?", and a merged codebook hides the precedence of its layers
    behind a single hash. `Codebook.provenance_snapshot()` is the public answer, and it
    never exposes the source path.
    """
    snapshot = codebook.provenance_snapshot()
    return {
        "codebook_id": [str(snapshot["codebook_id"])],
        "codebook_version": [str(snapshot["version"])],
        "codebook_entries": [str(snapshot["entry_count"])],
    }


def _analysis_context(
    binding: Any, project_config: dict[str, Any], codebook: Any
) -> PipelineContext:
    """The per-worker context, carrying the revisions that produced each stored result (#459).

    ``codebook_revision`` holds the frozen file's SHA-256 because that is what the run
    manifest binds and `WorkerBinding.validate_files()` proves; ``codebook_provenance``
    adds what a hash cannot say -- the effective codebook's identity and the
    base/overlay layers it was merged from, so "which of the two produced this label"
    is answerable without the private inputs in hand.
    """
    manifest = binding.manifest
    snapshot = codebook.provenance_snapshot()
    return PipelineContext(
        project_context="AI26 distributed bounded test",
        project_config=project_config,
        config_revision=manifest.config_sha256,
        codebook_revision=manifest.codebook_sha256,
        codebook_provenance={
            "effective": snapshot,
            # getattr: a manifest object may predate these fields (and test doubles
            # model only the fields their call site reads), so absence is legal.
            "layers": [dict(layer) for layer in getattr(manifest, "codebook_layers", ())],
            "frozen_file_sha256": manifest.codebook_sha256,
            "frozen_fingerprint": getattr(manifest, "codebook_fingerprint", ""),
            "selection": "whole_codebook_as_context_no_per_item_selection",
        },
        provenance={
            "private_config_sha256": [manifest.config_sha256],
            "codebook_sha256": [manifest.codebook_sha256],
            "codebook_fingerprint": [str(snapshot["sha256"])],
            **_codebook_identity(codebook),
        },
    )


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
            from .strategies.providers import build_provider as _build_qwen_provider
            from .strategies.settings import ProviderSettings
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
        if roihu_profile.enabled() and media_enabled(self.context) and settings.object_backend != "s3":
            raise ValueError("Roihu media processing requires Allas/S3")
        if media_enabled(self.context):
            self.stager = stager if stager is not None else build_media_stager(settings)

    def __call__(self, task: TaskEnvelope) -> dict[str, Any]:
        record = self.handoff.resolve(task.record_ref)
        if tiktok_pilot.pilot_run(task.run_id) != tiktok_pilot.is_pilot(record):
            raise ValueError("Pilot and normal records require separate run namespaces")
        tiktok_pilot.check_record(record, materialized=False)
        if roihu_profile.enabled():
            from .modality_routing import build_modality_plan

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
            self.project_config.get(key) is True for key in
            ("media_analysis_enabled", "frame_analysis_enabled", "video_analysis_enabled")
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


def _maybe_rearm_terminal_failure_for_higher_budget(
    durable_store: DurableTaskStore, idempotency_key: str
) -> int:
    """Best-effort compatibility hook for stores that support #321 auto-rearm."""
    rearm = getattr(durable_store, "rearm_terminal_failure_if_budget_increased", None)
    if not callable(rearm):
        return 0
    return int(rearm(idempotency_key, structured_output_ceiling()))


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
                error = format_failure(
                    describe_failure(exc, stage=getattr(task, "task_type", ""))
                )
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


#: How many times one worker run will refund and re-queue the same task before leaving it to the next
#: seed cycle. Re-queueing immediately is right for a short outage and wrong for a long one, where it
#: would spin on the same document for the whole cycle; the ready handoff is still ready next cycle.
INFRASTRUCTURE_REFUND_LIMIT = 2

#: How many rejected handoffs a single seeding pass names individually before summarising the rest.
#: One bad row must be visible, but a corpus-wide identity regression must not fill the log.
_REJECTION_DETAIL_LIMIT = 20

#: What a seed cycle found when it published nothing. A cycle that publishes
#: nothing is not one situation but several, and before #382 they were
#: indistinguishable in the cron log.
SEED_SEEDED = "seeded"
SEED_BUDGET_ZERO = "budget_zero"
SEED_UPSTREAM_EMPTY = "upstream_empty"
SEED_ALL_REJECTED = "all_rejected"
SEED_NO_NEW_WORK = "no_new_work"
SEED_CAPACITY_DEFERRED = "capacity_deferred"


def seed_disposition(diagnostics: dict[str, int]) -> str:
    """Classify a seed cycle from its counts, without touching a queue or a store.

    ``upstream_empty`` is the one that matters: it means Collection handed over
    nothing for this run at all, so an idle analysis cycle is *not* evidence that
    the corpus is fully analysed. It may equally mean the frozen run id, the
    project id, or the Phase 1 date window no longer matches what Collection is
    publishing -- a pipeline that is silently reading nothing looks exactly like a
    pipeline with nothing left to do.

    ``all_rejected`` is its mirror image and must not be confused with it: rows *did*
    arrive, and every one of them was refused. Reporting that as "no new work" would
    turn an identity regression into a quiet queue.

    This is the complement of the handoff quarantine: the quarantine names rows that
    arrived and could not be used, this names what the zero means.
    """
    if diagnostics.get("capacity_deferred", 0) > 0 and diagnostics.get("published", 0) == 0:
        # Nothing was published because the provider refused this work recently, not because the
        # corpus is analysed. Saying so keeps a capacity outage from reading as a finished corpus.
        return SEED_CAPACITY_DEFERRED
    if diagnostics.get("published", 0) > 0:
        return SEED_SEEDED
    if diagnostics.get("limit", 0) < 1:
        return SEED_BUDGET_ZERO
    if diagnostics.get("examined", 0) == 0:
        return SEED_UPSTREAM_EMPTY
    if diagnostics.get("rejected", 0) > 0 and diagnostics["rejected"] >= diagnostics["examined"]:
        return SEED_ALL_REJECTED
    return SEED_NO_NEW_WORK


def _accepts_keyword(func: Any, name: str) -> bool:
    """Does ``func`` accept ``name`` as a keyword (explicitly or via ``**kwargs``)?"""
    try:
        parameters = inspect.signature(func).parameters
    except (TypeError, ValueError):  # builtins and C callables: assume yes rather than refuse work
        return True
    if name in parameters:
        return True
    return any(parameter.kind is inspect.Parameter.VAR_KEYWORD for parameter in parameters.values())


def seed_ready_tasks(
    binding: WorkerBinding,
    handoff: MongoCollectionHandoff,
    queue: TaskQueue,
    durable_store: DurableTaskStore,
    *,
    limit: int,
    page_size: int | None = None,
    fingerprint: str = "",
    rejected: list[dict[str, str]] | None = None,
    diagnostics: dict[str, int] | None = None,
    backfill_limit: int = 0,
    backfill_exclude_platforms: Sequence[str] | None = None,
) -> int:
    """Queue ready handoffs, quarantining any that cannot become a task (issue #382).

    A ready handoff that is missing its identity -- no ``source_url`` or no ``handoff_key`` -- raises inside
    :meth:`WorkerBinding.task_from_handoff`. Before this change that exception propagated out of
    the whole seeding pass, so **one malformed row stopped every remaining record in the batch and
    every later tick re-read the same row and failed again**: the pipeline stalled until a human
    noticed, and the stall looked like an idle cycle rather than a refusal.

    The upstream Multimodal-Analysis fixes #299, #303 and #304 all describe this class from three
    angles: one unidentifiable media row crashed a country batch, identity had to be *recovered*
    where it was provable, and rows that could not be identified at all had to be quarantined with
    an audit rather than dropped or allowed to block the job.

    So a rejected handoff is now **skipped, named and counted** -- never silently discarded, because
    it stays in the collection and stays visible:

    * if ``rejected`` is given, one record per rejection is appended with the handoff key and the
      reason, so a caller can persist or report it;
    * the first :data:`_REJECTION_DETAIL_LIMIT` are logged individually and the remainder summed,
      so a systemic failure is loud once rather than loud ten thousand times;
    * seeding continues, and the record stays ``ready`` upstream, so the next tick retries it. A
      quarantine is not a deletion.

    The two out-parameters answer different halves of the same question. ``rejected`` explains rows
    that *arrived and could not be used*. ``diagnostics`` explains a pass that published **nothing**,
    where the counts behind the zero are the whole answer: work already done at this generation,
    permanent failures, a zero budget, or nothing handed over at all. Without it those cases were
    the same empty log line. See :func:`seed_disposition`.

    Return value stays the number of tasks **published**, so the meaning a caller already relies on
    is unchanged.
    """
    counts = {
        "limit": max(limit, 0),
        "examined": 0,
        "published": 0,
        "already_analyzed": 0,
        "terminal_failure": 0,
        # #569: ready work the provider refused within the backoff window, so a capacity outage is
        # visible in the seed disposition instead of looking like an empty ready set.
        "capacity_deferred": 0,
        "rearmed": 0,
        "rejected": 0,
        # #429: the drain the priority order cannot reach. Reported every cycle so the pool is
        # measurable from the log instead of needing a separate daily query.
        "backfill_limit": max(min(backfill_limit, limit), 0),
        "backfill_examined": 0,
        "backfill_published": 0,
        "backfill_oldest_published_at": "",
    }
    rejections = 0
    try:
        if limit < 1:
            return 0
        batch_size = max(1, page_size or limit)

        def publish_envelope(envelope: dict[str, Any], *, backfill: bool) -> bool:
            """Publish one handoff if it is genuinely new work. Returns True when published."""
            nonlocal rejections
            route = None
            try:
                task = binding.task_from_handoff(envelope)
                if tiktok_pilot.pilot_run(getattr(task, "run_id", "")) or envelope.get("collection_id") == tiktok_pilot.SAMPLE:
                    if not tiktok_pilot.pilot_run(getattr(task, "run_id", "")):
                        raise ValueError("Pilot cannot enter the normal queue")
                    record = handoff.resolve(task.record_ref)
                    if not tiktok_pilot.is_pilot(record):
                        raise ValueError("Non-pilot record in pilot queue")
                if isinstance(queue, ModalityQueue):
                    try:
                        route = queue.resolve_route(task)
                    except (KeyError, TypeError, ValueError):
                        raise ValueError("invalid or unsupported canonical live record") from None
            except (KeyError, TypeError, ValueError) as exc:
                rejections += 1
                record = {
                    "handoff_key": str(envelope.get("handoff_key") or ""),
                    "run_id": str(envelope.get("run_id") or ""),
                    "reason": f"{type(exc).__name__}: {exc}",
                }
                if rejected is not None:
                    rejected.append(record)
                if rejections <= _REJECTION_DETAIL_LIMIT:
                    logger.warning(
                        "AI26 handoff quarantined at seed: handoff_key=%s reason=%s "
                        "(it stays ready upstream and is retried next cycle)",
                        record["handoff_key"] or "<missing>",
                        record["reason"],
                    )
                return False
            ledger = getattr(handoff, "relevance", None)
            if getattr(handoff, "step0_required", False) and ledger is not None and ledger.excluded(task):
                counts["non_relevant"] = counts.get("non_relevant", 0) + 1
                return False
            if durable_store.has_result(task.idempotency_key, fingerprint):
                counts["already_analyzed"] += 1
                return False
            deferral = getattr(durable_store, "has_capacity_deferral", None)
            if deferral is not None and deferral(
                task.idempotency_key, within_minutes=backoff_minutes()
            ):
                # #569: the provider refused this document recently; paying the scheduler timeout again
                # this cycle would starve every other task in the ready set.
                counts["capacity_deferred"] += 1
                return False
            if durable_store.has_terminal_failure(task.idempotency_key):
                rearmed = _maybe_rearm_terminal_failure_for_higher_budget(
                    durable_store, task.idempotency_key
                )
                if rearmed:
                    counts["rearmed"] += rearmed
                    logger.info(
                        "Automatically re-armed %s terminal truncation failure record(s) "
                        "for %s during seed after structured-output ceiling increase",
                        rearmed,
                        task.idempotency_key,
                    )
                if durable_store.has_terminal_failure(task.idempotency_key):
                    counts["terminal_failure"] += 1
                    return False
            if isinstance(queue, ModalityQueue):
                queue.publish_routed(task, route)
            else:
                queue.publish(task)
            counts["published"] += 1
            if backfill:
                counts["backfill_published"] += 1
                published_at = str(envelope.get("published_at") or "")
                if published_at and not counts["backfill_oldest_published_at"]:
                    counts["backfill_oldest_published_at"] = published_at
            return True

        def walk(fetch, *, quota: int, backfill: bool) -> None:
            """Walk one ordering until the cycle's budget is spent or the frame ends."""
            offset = 0
            while counts["published"] < quota:
                envelopes = fetch(limit=batch_size, offset=offset)
                if not envelopes:
                    break
                offset += len(envelopes)
                if backfill:
                    counts["backfill_examined"] += len(envelopes)
                else:
                    counts["examined"] += len(envelopes)
                for envelope in envelopes:
                    publish_envelope(envelope, backfill=backfill)
                    if counts["published"] >= quota:
                        break
                if len(envelopes) < batch_size:
                    break

        # #429: the oldest waiting documents get a reserved slice of the budget *first*, because the
        # priority walk below spends everything it is given inside the highest tier it can reach. A
        # reserved slice is what turns "never reached" into "draining at N per cycle"; without it,
        # ordering alone still loses to a tier that receives new work every hour.
        backfill_reader = getattr(handoff, "oldest_ready_handoffs", None)
        backfill_quota = min(max(backfill_limit, 0), limit)
        if getattr(handoff, "live_route", "") and not tiktok_pilot.pilot_run(binding.manifest.run_id):
            backfill_quota = 0
            counts["backfill_limit"] = 0
        backfill_excluded = [
            str(name).strip() for name in (backfill_exclude_platforms or []) if str(name).strip()
        ]
        counts["backfill_excluded_platforms"] = len(backfill_excluded)
        if backfill_quota and callable(backfill_reader):
            # #433: the reserved slice must be reachable by the pool it was created for. An exclusion is
            # passed only when configured, so a reader that does not implement it keeps working and the
            # default behaviour is exactly the pre-#433 behaviour.
            reader_kwargs: dict[str, Any] = {}
            if backfill_excluded:
                if _accepts_keyword(backfill_reader, "exclude_platforms"):
                    reader_kwargs["exclude_platforms"] = backfill_excluded
                    logger.info(
                        "AI26 backfill slice excludes platform(s) %s for the oldest-first walk (#433)",
                        ", ".join(backfill_excluded),
                    )
                else:
                    logger.warning(
                        "AI26 backfill exclusion requested (%s) but this handoff reader cannot skip a "
                        "platform; the reserved slice keeps its pre-#433 ordering",
                        ", ".join(backfill_excluded),
                    )
            walk(
                lambda **kwargs: backfill_reader(
                    binding.manifest.run_id, **kwargs, **reader_kwargs
                ),
                quota=backfill_quota,
                backfill=True,
            )
        elif backfill_quota:
            logger.warning(
                "AI26 backfill requested (%d of %d) but this handoff reader cannot walk the frame "
                "oldest-first; the never-analysed tail will not drain this cycle",
                backfill_quota,
                limit,
            )

        walk(
            lambda **kwargs: handoff.ready_handoffs(binding.manifest.run_id, **kwargs),
            quota=limit,
            backfill=False,
        )
        counts["rejected"] = rejections
        if rejections > _REJECTION_DETAIL_LIMIT:
            logger.error(
                "AI26 handoff quarantine: %d ready handoff(s) could not become tasks this cycle; "
                "%d named individually above, %d more suppressed. They remain ready upstream and "
                "will be retried, so this will repeat every cycle until the identities are repaired.",
                rejections,
                _REJECTION_DETAIL_LIMIT,
                rejections - _REJECTION_DETAIL_LIMIT,
            )
        return counts["published"]
    finally:
        if diagnostics is not None:
            diagnostics.clear()
            diagnostics.update(counts)


def build_worker(
    binding: WorkerBinding, settings: Settings
) -> tuple[TaskWorker, MongoCollectionHandoff]:
    binding.validate_runtime_code()
    enforce_local_model(binding.manifest)
    policy = load_ai26_runtime_policy()
    if settings.project_id != binding.manifest.project_id:
        raise ValueError("settings project_id does not match frozen run manifest")
    if settings.project_id != policy.study_id:
        raise ValueError("settings project_id does not match canonical Phase 1 AI26 profile")
    if tiktok_pilot.pilot_run(binding.manifest.run_id):
        tiktok_pilot.require_roihu()
    handoff = MongoCollectionHandoff(settings, not_before=policy.date_after)
    queue: TaskQueue
    if getattr(handoff, "live_route", "") and not tiktok_pilot.pilot_run(binding.manifest.run_id):
        if os.environ.get("LACLAUGPT_AI26_SHARED_LEASE") != "1":
            raise ValueError("live scheduling requires the shared AI26 lease")

        def stream(route: str) -> TaskQueue:
            return redis_queue_from_settings(
                settings, run_id=binding.manifest.run_id + ":live-v1:" + route,
                worker_id=binding.worker_id,
            )

        queue = ModalityQueue(
            stream("text"), stream("video") if handoff.live_route == "video-first" else None,
            handoff.live_task_route,
        )
    else:
        queue = redis_queue_from_settings(
            settings, run_id=binding.manifest.run_id, worker_id=binding.worker_id,
        )
    durable = durable_store_from_settings(settings, run_id=binding.manifest.run_id)
    worker_provenance = {**binding.provenance(), **policy.provenance()}
    fingerprint = ai26_generation_fingerprint(model=binding.manifest.model) if roihu_profile.enabled() else ai26_generation_fingerprint()
    worker_provenance = {**worker_provenance, "generation_fingerprint": fingerprint}
    handler = AI26Handler(binding, settings, handoff)
    if getattr(handoff, "live_route", "") == "video-first" and not tiktok_pilot.pilot_run(binding.manifest.run_id):
        if not media_enabled(handler.context):
            raise ValueError("video-first requires an explicitly media-enabled Analysis profile")
    worker = AI26TaskWorker(
        queue=queue,
        durable_store=durable,
        handler=handler,
        worker_id=binding.worker_id,
        provenance=worker_provenance,
        validator=binding.validate_task,
        generation_fingerprint=fingerprint,
    )
    return worker, handoff


def _cycle_exit_code(counts: dict[str, int]) -> int:
    if counts.get("provider_unavailable", 0):
        return 75  # EX_TEMPFAIL: provider capacity, not watchdog timeout
    failures = counts.get("retry", 0) + counts.get("dead-letter", 0)
    if counts.get("completed", 0) + counts.get("skipped", 0) == 0 and failures > 0:
        return 1
    if counts.get("seeded", 0) > 0 and counts.get("completed", 0) + counts.get("skipped", 0) == 0:
        return 1
    return 0


def _write_ai26_progress(counts: dict[str, int], phase: str) -> None:
    """Best-effort, private count-only progress checkpoint (#512), never a liveness claim.

    A task may spend many minutes inside its first model call, so a stale checkpoint
    is a diagnostic signal only, not sufficient grounds to terminate a worker.
    """
    target = os.environ.get("LACLAUGPT_AI26_PROGRESS_PATH", "").strip()
    if not target:
        return
    path = Path(target)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temporary.open("w", encoding="utf-8") as stream:
            os.chmod(temporary, 0o600)
            json.dump(
                {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                    "phase": phase,
                    "pid": os.getpid(),
                    "claims": counts.get("claims", 0),
                    "completed": counts.get("completed", 0),
                    "duplicate": counts.get("duplicate", 0),
                    "retry": counts.get("retry", 0),
                    "dead_letter": counts.get("dead-letter", 0),
                },
                stream,
                sort_keys=True,
            )
            stream.write("\n")
        os.replace(temporary, path)
    except OSError as exc:
        logger.warning("AI26 progress checkpoint unavailable: %s", type(exc).__name__)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _run_bounded_cycle(
    worker: TaskWorker,
    *,
    max_tasks: int,
    reclaim_idle_ms: int | None,
    max_claims: int | None = None,
    seeded: int = 0,
    provider_abort_after: int | None = None,
) -> tuple[dict[str, int], dict[str, int]]:
    """Run a bounded cycle where duplicate claims do not consume the work budget.

    max_tasks bounds non-duplicate outcomes (completed/retry/dead-letter).
    max_claims independently caps queue scanning so a pathological stale stream
    cannot create an unbounded cycle.
    """
    work_limit = max(max_tasks, 0)
    claim_limit = max(max_claims, 0) if max_claims is not None else max(1000, work_limit * 100)
    counts = {
        "completed": 0,
        "duplicate": 0,
        "retry": 0,
        "dead-letter": 0,
        "quarantined": 0,
        "idle": 0,
        "seeded": max(seeded, 0),
        "claims": 0,
        "resume_invalidated": 0,
        CAPACITY_OUTCOME: 0,
    }
    failure_classes: dict[str, int] = {}
    #: Issue #763: the taxonomy catch-all rewrites a vocabulary miss into `other` and keeps the
    #: original in a bounded in-process ledger. Drain it per task so the coercion is measured
    #: rather than only logged.
    taxonomy_substitutions: list[dict[str, Any]] = []
    cycle_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    work_units = 0
    capacity_streak = 0
    _write_ai26_progress(counts, "ready")
    while work_units < work_limit and counts["claims"] < claim_limit:
        _write_ai26_progress(counts, "running_task")
        outcome = worker.run_once(reclaim_idle_ms=reclaim_idle_ms)
        counts["claims"] += 1
        counts[outcome] = counts.get(outcome, 0) + 1
        counts["quarantined"] += int(getattr(worker, "last_quarantined", 0))
        counts["resume_invalidated"] += int(getattr(worker, "last_resume_invalidated", 0))
        taxonomy_substitutions.extend(drain_taxonomy_substitutions())
        failure_class = getattr(worker, "last_failure_class", None)
        if failure_class:
            failure_classes[failure_class] = failure_classes.get(failure_class, 0) + 1
        _write_ai26_progress(counts, "task_finished")
        if getattr(worker, "last_provider_capacity_failure", False):
            capacity_streak += 1
        elif outcome not in ("duplicate", "idle"):
            capacity_streak = 0
        if capacity_streak >= (provider_abort_after or abort_after()):
            counts["provider_unavailable"] = 1
            logger.warning(
                "AI26 cycle parked: provider_unavailable reason=%s consecutive_failures=%d "
                "exit_code=%d (seed pass defers such tasks for %d min)",
                getattr(worker, "last_capacity_reason", "") or "provider_capacity",
                capacity_streak,
                EXIT_PROVIDER_UNAVAILABLE,
                backoff_minutes(),
            )
            break
        if outcome == "idle":
            break
        if outcome != "duplicate":
            work_units += 1
    # Expose the drain on the worker so the caller can persist it with the run's own identity; an
    # attribute rather than a third return value keeps every existing caller and test signature.
    worker.taxonomy_substitutions = taxonomy_substitutions
    worker.cycle_id = cycle_id
    counts["taxonomy_coerced"] = len(taxonomy_substitutions)
    _write_ai26_progress(counts, "cycle_finished")
    return counts, failure_classes


def _cycle_exit_status(
    *,
    attempted: int,
    completed: int,
    duplicate: int = 0,
    retry: int = 0,
    dead_letter: int = 0,
) -> int:
    """Compatibility helper used by regression tests for issue #101."""
    if attempted <= 0 or completed > 0 or duplicate == attempted:
        return 0
    if retry == 0 and dead_letter == 0:
        return 0
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one or more AI26 distributed analysis tasks")
    parser.add_argument("--run-manifest", required=True)
    parser.add_argument("--private-config", required=True)
    parser.add_argument("--codebook", required=True)
    parser.add_argument("--worker-id")
    parser.add_argument("--max-tasks", type=int, default=10)
    parser.add_argument(
        "--max-claims",
        type=int,
        default=None,
        help=(
            "Safety cap on queue entries examined in one cycle. "
            "--max-tasks counts non-duplicate work, not stale duplicate claims."
        ),
    )
    parser.add_argument("--reclaim-idle-ms", type=int, default=900_000)
    parser.add_argument(
        "--backfill-tasks",
        type=int,
        default=int(os.environ.get("LACLAUGPT_AI26_BACKFILL_TASKS", "3")),
        help=(
            "Slots of the cycle budget reserved for the oldest never-analysed documents (#429). "
            "0 restores the pure priority order, which never reaches the tail of the ready frame."
        ),
    )
    parser.add_argument(
        "--backfill-exclude-platforms",
        default=os.environ.get("LACLAUGPT_AI26_BACKFILL_EXCLUDE_PLATFORMS", ""),
        help=(
            "Comma-separated platforms the oldest-first backfill slice must skip (#433). "
            "Empty by default: nothing changes until a closed stratum is named here."
        ),
    )
    parser.add_argument("--seed-ready", action="store_true")
    parser.add_argument(
        "--rearm-failed",
        action="append",
        default=[],
        metavar="IDEMPOTENCY_KEY",
        help="Re-arm a terminally failed document so a later seed cycle may retry it.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    # The worker reports its per-cycle counts and diagnostics through the
    # ``laclaugpt_data_analysis`` logger. Without an installed handler those
    # INFO records fall back to ``logging.lastResort`` (WARNING) and are
    # dropped, so the cron log only ever showed warnings and the documented
    # LACLAUGPT_DEBUG=1 verbose mode was inert. Install the debug-mode
    # configuration first so the cycle summary reaches stderr (the cron log)
    # on every run, at INFO by default and DEBUG when requested.
    configure_logging()
    args = _parser().parse_args(argv)
    private_root = os.environ.get("LACLAUGPT_PRIVATE_CONFIG_DIR", "")
    if not private_root:
        raise SystemExit("LACLAUGPT_PRIVATE_CONFIG_DIR is required")
    settings = load_settings()
    binding = WorkerBinding.build(
        manifest_path=args.run_manifest,
        private_root=private_root,
        private_config=args.private_config,
        codebook=args.codebook,
        worker_id=args.worker_id,
    )
    worker, handoff = build_worker(binding, settings)
    for idempotency_key in args.rearm_failed:
        rearmed = worker.durable_store.rearm_terminal_failure(idempotency_key)
        logger.info("Re-armed terminal failure %s: records=%d", idempotency_key, rearmed)
    seeded = 0
    rejected_handoffs: list[dict[str, str]] = []
    seed_diagnostics: dict[str, int] = {}
    if args.seed_ready:
        seeded = seed_ready_tasks(
            binding,
            handoff,
            worker.queue,
            worker.durable_store,
            limit=max(args.max_tasks, 0),
            backfill_limit=max(args.backfill_tasks, 0),
            backfill_exclude_platforms=[
                name.strip()
                for name in str(args.backfill_exclude_platforms).split(",")
                if name.strip()
            ],
            fingerprint=worker.generation_fingerprint,
            rejected=rejected_handoffs,
            diagnostics=seed_diagnostics,
        )
        disposition = seed_disposition(seed_diagnostics)
        if disposition == SEED_UPSTREAM_EMPTY:
            # An idle analysis cycle and an empty upstream are the same log line
            # unless this is said out loud. Do not let a drained queue stand in
            # for a drained corpus.
            logger.warning(
                "AI26 seed found no ready handoff for run %s (examined=0 limit=%d): "
                "Collection handed over nothing. Confirm the frozen run id, project_id "
                "and Phase 1 date window before reading an idle cycle as a complete corpus.",
                binding.manifest.run_id,
                args.max_tasks,
            )
        else:
            logger.info(
                "AI26 seed disposition=%s run=%s %s",
                disposition,
                binding.manifest.run_id,
                seed_diagnostics,
            )
    counts, failure_classes = _run_bounded_cycle(
        worker,
        max_tasks=args.max_tasks,
        reclaim_idle_ms=args.reclaim_idle_ms,
        max_claims=args.max_claims,
        seeded=seeded,
    )
    if (
        seeded > 0
        and counts["completed"] == 0
        and counts.get("skipped", 0) == 0
        and counts["retry"] == 0
        and counts["dead-letter"] == 0
    ):
        logger.warning(
            "AI26 worker made no analysis progress despite %d newly seeded ready task(s); "
            "claims=%d duplicates=%d",
            seeded,
            counts["claims"],
            counts["duplicate"],
        )
    failures_collection = getattr(worker.durable_store, "failures", None)
    if counts.get("taxonomy_coerced") and failures_collection is not None:
        try:
            drift = summarise_and_write(
                failures_collection,
                worker.taxonomy_substitutions,
                project_id=binding.manifest.project_id,
                run_id=binding.manifest.run_id,
                codebook_revision=binding.manifest.codebook_sha256,
                cycle_id=worker.cycle_id,
            )
            if drift:
                # Warn rather than info: while this is non-zero, any distribution over these fields is
                # a mixture of genuine `other` and coerced near-misses (issue #763).
                logger.warning(
                    "AI26 taxonomy coercion: %d value(s) recorded as 'other' across %d distinct "
                    "value(s), codebook=%s cycle=%s; distributions over these fields are a mixture "
                    "until this rate is reported",
                    drift["total_coerced"],
                    drift["distinct_values"],
                    drift["codebook_revision"],
                    drift["cycle_id"],
                )
        except Exception as exc:  # a telemetry write must not fail the run, but must not be silent
            logger.warning(
                "AI26 taxonomy telemetry unavailable: %s: %s", type(exc).__name__, exc
            )

    failure_summary = worker.durable_store.failure_summary()
    counts["handoff_rejected"] = len(rejected_handoffs)
    logger.info(
        "AI26 worker cycle: %s failure_classes=%s failure_summary=%s",
        counts,
        failure_classes,
        failure_summary,
    )
    if rejected_handoffs:
        logger.error(
            "AI26 handoff quarantine this cycle: %d ready handoff(s) could not be turned into "
            "tasks and were skipped, not deleted. First key: %s",
            len(rejected_handoffs),
            rejected_handoffs[0]["handoff_key"] or "<missing>",
        )
    return _cycle_exit_code(counts)


if __name__ == "__main__":
    raise SystemExit(main())
