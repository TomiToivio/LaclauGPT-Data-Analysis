"""Staging contract and models: the ObjectStore protocol, staging errors, the cache policy, a staged object and a report."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class ObjectStore(Protocol):
    """The subset of the artifact-store contract staging depends on.

    Only a download method is required. ``stat_ref`` is optional: when a store
    exposes it, staging uses it to pre-check existence and enforce the
    per-object size bound before spending bandwidth.
    """

    def download_to(self, key: str, target: str | Path) -> Path: ...
    def download_ref(self, ref: str, target: str | Path) -> Path: ...
    def stat_ref(self, ref: str) -> dict[str, Any] | None: ...


class StagingError(RuntimeError):
    """Base class for staging failures."""


class ObjectMissingError(StagingError):
    """The referenced object does not exist remotely (permanent)."""


class ObjectCorruptError(StagingError):
    """The object downloaded but failed integrity verification (permanent)."""


class ObjectUnavailableError(StagingError):
    """The object could not be fetched right now (retriable)."""


class StagingPolicy:
    """Bounded cache policy. Defaults are conservative for a shared server.

    Pruning is opt-out rather than opt-in: passing ``max_age_seconds=0`` AND
    ``max_cache_bytes=None`` disables automatic eviction, which is the
    configured Laskin behaviour (retain staged objects until an operator clears
    them). Pruning only ever removes *local* cache entries; the canonical remote
    object is never touched.
    """

    def __init__(
        self,
        *,
        max_cache_bytes: int | None = 8 * 1024**3,
        max_object_bytes: int | None = 512 * 1024**2,
        max_age_seconds: int = 14 * 24 * 3600,
        verify_cached_size: bool = True,
    ) -> None:
        if max_cache_bytes is not None and max_cache_bytes < 1:
            raise ValueError("max_cache_bytes must be positive (or None to disable)")
        if max_object_bytes is not None and max_object_bytes < 1:
            raise ValueError("max_object_bytes must be positive (or None to disable)")
        if max_age_seconds < 0:
            raise ValueError("max_age_seconds must not be negative")
        self.max_cache_bytes = max_cache_bytes
        self.max_object_bytes = max_object_bytes
        self.max_age_seconds = max_age_seconds
        #: Compare a cache entry against the store's reported size before reusing it when the
        #: record carries no checksum. One metadata call per cache hit; the alternative is
        #: upstream #297's failure mode, where a truncated or replaced object is reused forever
        #: because "the file exists" was the only test. Entries whose remote size cannot be
        #: established (store without ``stat_ref``, network error, object gone) are still reused:
        #: dropping a perfectly good local copy because the network is down would lose data.
        self.verify_cached_size = verify_cached_size
        if max_cache_bytes is None and max_age_seconds == 0:
            logger.warning(
                "media staging cache pruning is DISABLED; staged objects are retained "
                "until they are cleared manually"
            )

    @property
    def pruning_enabled(self) -> bool:
        return self.max_cache_bytes is not None or self.max_age_seconds > 0


@dataclass(frozen=True, slots=True)
class StagedObject:
    """Outcome of staging one object reference."""

    ref: str
    path: Path | None
    status: str  # cached | downloaded | missing | rejected | corrupt | failed
    byte_size: int | None = None
    checksum: str | None = None
    cache_key: str = ""
    reason: str = ""

    @property
    def local_available(self) -> bool:
        return self.path is not None and self.status in {"cached", "downloaded"}

    @property
    def retriable(self) -> bool:
        return self.status == "failed"

    def provenance(self) -> dict[str, Any]:
        """Credential-free staging record; safe to persist in model provenance."""
        return {
            "object_cache_key": self.cache_key,
            "object_status": self.status,
            "object_byte_size": self.byte_size,
            "object_checksum": self.checksum,
            "object_reason": self.reason,
        }


@dataclass
class StagingReport:
    """Aggregate outcome for one record."""

    staged: list[StagedObject] = field(default_factory=list)
    cache_hits: int = 0
    downloads: int = 0
    #: Cache entries that were present but refused (empty, checksum or size mismatch) and were
    #: fetched again. Counted separately from ``downloads`` so a cache that keeps going bad is
    #: visible rather than looking like ordinary first-time work.
    invalidated: int = 0
    pruned_files: int = 0
    pruned_bytes: int = 0

    @property
    def ok(self) -> bool:
        return all(item.local_available or item.status == "missing" for item in self.staged)

    @property
    def local_paths(self) -> list[Path]:
        return [item.path for item in self.staged if item.local_available and item.path]

    def provenance(self) -> dict[str, Any]:
        return {
            "staged_objects": [item.provenance() for item in self.staged],
            "staging_cache_hits": self.cache_hits,
            "staging_downloads": self.downloads,
            "staging_invalidated_cache_hits": self.invalidated,
        }
