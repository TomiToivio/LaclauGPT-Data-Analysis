"""Shared Redis/MongoDB/S3 namespace derivation for distributed LaclauGPT projects."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_MONGO_KINDS = {
    "records",
    "annotations",
    "reviews",
    "runs",
    "artifacts",
    "periodic_summaries",
    "analysis_results",
    "analysis_failures",
    # Issue #597: the Step 0 relevance gate records one decision per examined post, and the worker
    # reads it before a document may enter steps 1-9. The contract test walks the source for literal
    # `mongo_collection("...")` names, so a namespace shipped without an entry here fails there.
    "relevance_decisions",
    # Issue #929: a Stage 2 step-2 projection is a reading with its own prompt and its own failure
    # mode, so it gets its own collection instead of sharing `analyses`. Registered here so the
    # projection name is derived from the same vocabulary as every other collection.
    "projections",
    # Cross-module pipeline states from issue #20. These correspond to
    # Collection -> Analysis-in-progress -> Visualization-ready records.
    "raw",
    "processing",
    "analyzed",
}
_S3_KINDS = {
    "raw",
    "canonical",
    "media",
    "transcripts",
    "frames",
    "analysis",
    "codebooks",
    "manifests",
    "exports",
    "runs",
}
# Keep this namespace vocabulary reusable across the modular LaclauGPT stack.
_MODULES = {"collection", "analysis", "visualization", "storage", "simulation"}


def validate_project_id(project_id: str) -> str:
    """Validate and return a project id, raising ValueError when it cannot serve as a namespace segment."""
    if not _PROJECT_ID.fullmatch(project_id):
        raise ValueError(
            "project_id must match ^[a-z0-9][a-z0-9_-]{1,63}$; "
            "examples: ai26, ep24, brazil26, hungary26"
        )
    return project_id


def _segment(value: str, *, label: str) -> str:
    value = value.strip("/")
    if not value or value in {".", ".."} or "/../" in f"/{value}/":
        raise ValueError(f"invalid {label}: {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class ProjectNamespace:
    """The Redis, MongoDB and object-store naming scheme for one project. Every derived name starts here so two projects cannot collide."""

    project_id: str
    redis_prefix: str = "laclaugpt"
    mongo_database: str = "laclaugpt"
    mongo_separator: str = "__"
    s3_prefix_root: str = "projects"

    def __post_init__(self) -> None:
        validate_project_id(self.project_id)
        _segment(self.redis_prefix, label="redis_prefix")
        _segment(self.mongo_database, label="mongo_database")
        _segment(self.s3_prefix_root, label="s3_prefix_root")
        if not self.mongo_separator:
            raise ValueError("mongo_separator must not be empty")

    @property
    def redis_base(self) -> str:
        """Redis prefix shared by all keys for this project (``redis_prefix:project_id``)."""
        return f"{self.redis_prefix}:{self.project_id}"

    def redis_key(self, *parts: str) -> str:
        """Compose a full Redis key from the base prefix and additional path segments."""
        safe = [_segment(part, label="redis key segment") for part in parts]
        return ":".join((self.redis_base, *safe))

    def manifest_key(self, revision: str = "current") -> str:
        """Redis key for the analysis manifest (``redis_base:manifest:{revision}``)."""
        return self.redis_key("manifest", revision)

    def settings_key(self, module: str, revision: str = "current") -> str:
        """Redis key for configuration settings of a registered module."""
        if module not in _MODULES:
            raise ValueError(f"unknown module: {module}")
        return self.redis_key("settings", module, revision)

    def codebook_key(self, name: str, revision: str = "current") -> str:
        """Redis key for one versioned codebook stored in Redis."""
        return self.redis_key("codebook", name, revision)

    def stream_key(self, name: str) -> str:
        """Redis Streams key for message queue channels."""
        return self.redis_key("stream", name)

    def worker_key(self, module: str, worker_id: str) -> str:
        """Redis key for declaring or discovering a worker's hardware capability."""
        if module not in _MODULES:
            raise ValueError(f"unknown module: {module}")
        return self.redis_key("worker", module, worker_id)

    def lock_key(self, name: str) -> str:
        """Redis key for distributed locking / best-effort lease coordination."""
        return self.redis_key("lock", name)

    def mongo_collection(self, kind: str) -> str:
        """Derive the MongoDB collection name for a registered data kind."""
        if kind not in _MONGO_KINDS:
            raise ValueError(f"unknown MongoDB collection kind: {kind}")
        return f"{self.project_id}{self.mongo_separator}{kind}"

    def s3_key(self, kind: str, *parts: str) -> str:
        """Construct an S3 object key under ``s3_prefix_root/project_id/kind/...``."""
        if kind not in _S3_KINDS:
            raise ValueError(f"unknown S3 object kind: {kind}")
        safe = [_segment(part, label="S3 key segment") for part in parts]
        prefix = f"{self.s3_prefix_root}/{self.project_id}/{kind}"
        return "/".join((prefix, *safe)) if safe else f"{prefix}/"

    def s3_uri(self, bucket: str, kind: str, *parts: str) -> str:
        """Build an ``s3://`` URI for the given S3 key under this project's bucket prefix."""
        return f"s3://{_segment(bucket, label='bucket')}/{self.s3_key(kind, *parts)}"
