"""AI26 distributed worker built on the generic task-queue contract.

Redis is coordination only, MongoDB owns durable canonical/result state, and the
existing canonical pipeline performs analysis. Private configuration and codebooks are
verified against a frozen run manifest before any task is processed.

Implementations live in the sibling modules (manifest, handoff, handler,
seeding, cli); this package re-exports the surface the old single module
exposed so existing imports keep working.
"""

from __future__ import annotations

from .cli import (
    _cycle_exit_code,
    _cycle_exit_status,
    _parser,
    _run_bounded_cycle,
    _write_ai26_progress,
    build_worker,
    main,
)
from .handler import (
    AI26Handler,
    AI26TaskWorker,
    _failure_diagnostics,
    is_infrastructure_failure,
)
from .handoff import (
    MongoCollectionHandoff,
    _analysis_context,
    _codebook_identity,
    _flatten_provenance,
    _positive_int,
    _publish_local_media_refs,
    build_media_stager,
    ready_handoff_query,
)
from .manifest import (
    _SOURCE_TREE_ROOTS,
    _SOURCE_TREE_SUFFIXES,
    AI26_MODEL,
    AI26_PROMPT_VERSION,
    FrozenRunManifest,
    WorkerBinding,
    _inside,
    _int_env,
    _load_project_config,
    _runtime_public_git_sha,
    _sha256,
    _source_tree_sha256,
    ai26_generation_fingerprint,
    collection_records_name,
    enforce_local_model,
    exception_site,
)
from .seeding import (
    _REJECTION_DETAIL_LIMIT,
    INFRASTRUCTURE_REFUND_LIMIT,
    SEED_ALL_REJECTED,
    SEED_BUDGET_ZERO,
    SEED_CAPACITY_DEFERRED,
    SEED_NO_NEW_WORK,
    SEED_SEEDED,
    SEED_UPSTREAM_EMPTY,
    _accepts_keyword,
    _maybe_rearm_terminal_failure_for_higher_budget,
    seed_disposition,
    seed_ready_tasks,
)

__all__ = [
    "AI26Handler",
    "AI26TaskWorker",
    "AI26_MODEL",
    "AI26_PROMPT_VERSION",
    "FrozenRunManifest",
    "INFRASTRUCTURE_REFUND_LIMIT",
    "MongoCollectionHandoff",
    "SEED_ALL_REJECTED",
    "SEED_BUDGET_ZERO",
    "SEED_CAPACITY_DEFERRED",
    "SEED_NO_NEW_WORK",
    "SEED_SEEDED",
    "SEED_UPSTREAM_EMPTY",
    "WorkerBinding",
    "_REJECTION_DETAIL_LIMIT",
    "_SOURCE_TREE_ROOTS",
    "_SOURCE_TREE_SUFFIXES",
    "_accepts_keyword",
    "_analysis_context",
    "_codebook_identity",
    "_cycle_exit_code",
    "_cycle_exit_status",
    "_failure_diagnostics",
    "_flatten_provenance",
    "_inside",
    "_int_env",
    "_load_project_config",
    "_maybe_rearm_terminal_failure_for_higher_budget",
    "_parser",
    "_positive_int",
    "_publish_local_media_refs",
    "_run_bounded_cycle",
    "_runtime_public_git_sha",
    "_sha256",
    "_source_tree_sha256",
    "_write_ai26_progress",
    "ai26_generation_fingerprint",
    "build_media_stager",
    "build_worker",
    "collection_records_name",
    "enforce_local_model",
    "exception_site",
    "is_infrastructure_failure",
    "main",
    "ready_handoff_query",
    "seed_disposition",
    "seed_ready_tasks",
]
