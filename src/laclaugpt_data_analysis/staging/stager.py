"""Bounded multimodal object staging: verify cache hits, download missing objects, verify size/checksum and prune the cache."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import Any

from ..checksums import sha256_file as _sha256_file
from .models import ObjectMissingError, ObjectStore, StagedObject, StagingPolicy, StagingReport
from .references import _digest, _dotted, object_references

logger = logging.getLogger(__name__)


class MediaStager:
    """Stage referenced objects into a bounded local cache directory."""

    def __init__(
        self,
        store: ObjectStore,
        cache_root: str | Path,
        *,
        policy: StagingPolicy | None = None,
        project_id: str = "",
    ) -> None:
        self.store = store
        self.cache_root = Path(cache_root)
        self.policy = policy or StagingPolicy()
        self.project_id = project_id
        #: Cache entries this stager refused to reuse, since it was created or since the last
        #: ``stage_record``. Non-zero here means the cache held something that could not be
        #: believed — the diagnostic upstream #300 asks for, without a second log stream.
        self.invalidated_cache_hits = 0

    def cache_key(self, ref: str) -> str:
        return _digest(f"{self.project_id}\n{ref}")

    def _target(self, ref: str, *, suffix: str = "") -> Path:
        key = self.cache_key(ref)
        name = Path(ref.split("?", 1)[0]).name or "object.bin"
        if suffix and not name.endswith(suffix):
            name = f"{name}{suffix}"
        return self.cache_root / key[:2] / key / name

    def _cached_stage(self, ref: str, checksum: str | None) -> StagedObject | None:
        """Return the cached StagedObject when the local copy can still be believed.

        A cache entry is reused only when it can still be believed: a checksum that matches, or
        (when the record carries none) a size that agrees with what the store reports. An empty
        file is never a valid object. An entry that fails verification is deleted locally, the
        invalidated counter is raised, and None tells the caller to fetch it again.
        """
        key = self.cache_key(ref)
        target = self._target(ref)

        if target.is_file():
            size = target.stat().st_size
            if checksum:
                actual = _sha256_file(target)
                if self._checksum_matches(actual, checksum):
                    return StagedObject(
                        ref=ref,
                        path=target,
                        status="cached",
                        byte_size=size,
                        checksum=actual,
                        cache_key=key,
                    )
                logger.debug("cached object failed checksum verification; refetching")
                target.unlink(missing_ok=True)
                self.invalidated_cache_hits += 1
            elif size <= 0:
                logger.warning("cached object is empty; refetching ref=%s cache_key=%s", ref, key)
                target.unlink(missing_ok=True)
                self.invalidated_cache_hits += 1
            elif not self._cached_size_is_stale(ref, size):
                return StagedObject(
                    ref=ref,
                    path=target,
                    status="cached",
                    byte_size=size,
                    cache_key=key,
                )
            else:
                target.unlink(missing_ok=True)
                self.invalidated_cache_hits += 1

        return None

    def stage(self, ref: str, *, checksum: str | None = None) -> StagedObject:
        """Stage one object reference, reusing a verified cache hit when possible.

        A cache entry is reused only when it can still be believed: a checksum that matches, or
        (when the record carries none) a size that agrees with what the store reports. An empty
        file is never a valid object — an interrupted write, a cleanup or a restore can leave one,
        and reusing it pushes the failure onto whichever reader opens it next (upstream #297's
        class). The remote object is never touched; an entry that fails verification is deleted
        locally and fetched again.
        """
        key = self.cache_key(ref)
        cached = self._cached_stage(ref, checksum)
        if cached is not None:
            return cached
        target = self._target(ref)
        # Confirm the remote object exists before spending bandwidth, and use the
        # reported size to enforce the per-object bound. Stores that do not expose
        # ``stat_ref`` simply skip this pre-flight check.
        info: dict[str, Any] | None = None
        stat = getattr(self.store, "stat_ref", None)
        if stat is not None:
            try:
                info = stat(ref)
            except ObjectMissingError:
                return StagedObject(
                    ref=ref, path=None, status="missing", cache_key=key, reason="object_not_found"
                )
            except Exception as exc:  # noqa: BLE001 - classification is the point
                return StagedObject(
                    ref=ref,
                    path=None,
                    status="failed",
                    cache_key=key,
                    reason=f"stat_failed:{type(exc).__name__}",
                )

        if info is None and stat is not None:
            return StagedObject(
                ref=ref, path=None, status="missing", cache_key=key, reason="object_not_found"
            )

        remote_size = info.get("byte_size") if info else None
        limit = self.policy.max_object_bytes
        if remote_size is not None and limit is not None and remote_size > limit:
            return StagedObject(
                ref=ref,
                path=None,
                status="corrupt",
                byte_size=remote_size,
                cache_key=key,
                reason="object_exceeds_max_object_bytes",
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".part")
        try:
            self._download(ref, temp)
        except ObjectMissingError:
            temp.unlink(missing_ok=True)
            return StagedObject(
                ref=ref, path=None, status="missing", cache_key=key, reason="object_not_found"
            )
        except ValueError as exc:
            # The store refused the reference by construction: ``S3ArtifactStore``
            # raises ValueError for a reference outside its configured bucket. An
            # immutable task cannot become referable by being replayed, so this is
            # permanent, not transient (#413). Classifying it as ``failed`` made
            # every AI26 X record abort in staging, because an X capture carries a
            # capture-side relative path in ``source.raw_ref`` beside the real
            # ``s3://`` object, and the abort path only checks ``retriable``.
            temp.unlink(missing_ok=True)
            logger.warning(
                "staged reference rejected by the object store (permanent): ref=%s reason=%s",
                ref,
                exc,
            )
            return StagedObject(
                ref=ref,
                path=None,
                status="rejected",
                cache_key=key,
                reason=f"ref_rejected:{type(exc).__name__}",
            )
        except Exception as exc:  # noqa: BLE001
            temp.unlink(missing_ok=True)
            return StagedObject(
                ref=ref,
                path=None,
                status="failed",
                cache_key=key,
                reason=f"download_failed:{type(exc).__name__}",
            )

        if not temp.is_file():
            return StagedObject(
                ref=ref,
                path=None,
                status="failed",
                cache_key=key,
                reason="download_produced_no_file",
            )

        actual_size = temp.stat().st_size
        if actual_size == 0 or (limit is not None and actual_size > limit):
            temp.unlink(missing_ok=True)
            return StagedObject(
                ref=ref,
                path=None,
                status="corrupt",
                byte_size=actual_size,
                cache_key=key,
                reason="object_size_invalid",
            )
        if remote_size is not None and actual_size != remote_size:
            temp.unlink(missing_ok=True)
            return StagedObject(
                ref=ref,
                path=None,
                status="corrupt",
                byte_size=actual_size,
                cache_key=key,
                reason="object_size_mismatch",
            )

        actual = _sha256_file(temp)
        if checksum and not self._checksum_matches(actual, checksum):
            temp.unlink(missing_ok=True)
            return StagedObject(
                ref=ref,
                path=None,
                status="corrupt",
                byte_size=actual_size,
                checksum=actual,
                cache_key=key,
                reason="object_checksum_mismatch",
            )

        temp.replace(target)
        return StagedObject(
            ref=ref,
            path=target,
            status="downloaded",
            byte_size=actual_size,
            checksum=actual,
            cache_key=key,
        )

    def _cached_size_is_stale(self, ref: str, cached_size: int) -> bool:
        """Whether the store reports a different size for ``ref`` than the cache entry has.

        ``False`` when the sizes agree, or when the question cannot be answered: no ``stat_ref``
        on the store, a transport error, or an object that has since disappeared remotely. Those
        are all cases where the local copy is the best information available, so it is kept — a
        network outage must not throw away media that was already staged successfully.
        """
        if not self.policy.verify_cached_size:
            return False
        stat = getattr(self.store, "stat_ref", None)
        if stat is None:
            return False
        try:
            info = stat(ref)
        except Exception as exc:  # noqa: BLE001 - unanswerable means "keep what we have"
            logger.debug("cannot verify cached object %s: %s", ref, exc)
            return False
        remote_size = (info or {}).get("byte_size")
        if remote_size is None:
            return False
        if int(remote_size) == cached_size:
            return False
        logger.warning(
            "cached object %s is %d bytes but the store reports %d; refetching",
            ref,
            cached_size,
            int(remote_size),
        )
        return True

    def _download(self, ref: str, target: Path) -> Path:
        """Download via whichever contract the store exposes.

        ``S3ArtifactStore`` provides ``download_ref`` (validating the bucket);
        ``LocalArtifactStore`` provides ``download_to``. Supporting both keeps
        staging usable against a local fake in tests and against Allas in
        production without duplicating the store's validation logic.
        """
        download_ref = getattr(self.store, "download_ref", None)
        if download_ref is not None:
            return download_ref(ref, target)
        return self.store.download_to(ref, target)

    @staticmethod
    def _checksum_matches(actual: str, expected: str) -> bool:
        return actual.casefold() == str(expected).strip().casefold().removeprefix("sha256:")

    def stage_record(self, record: Any, *, prefix: str = "") -> StagingReport:
        """Stage every object a record references, then apply the cache policy."""
        report = StagingReport()
        self.invalidated_cache_hits = 0
        checksums = self._record_checksums(record)
        addressable = getattr(self.store, "addressable", None)
        for ref in object_references(record, prefix=prefix):
            if callable(addressable) and not addressable(ref):
                # A producer-side relative path in `source.raw_ref` is not an object key (#413). Asking
                # the store to fetch it can only raise; recording it as skipped keeps the record's real
                # object stageable and keeps the provenance honest about what was ignored.
                report.staged.append(
                    StagedObject(
                        ref=ref,
                        path=None,
                        status="not_an_object",
                        cache_key="",
                        reason="reference is not addressable by this object store",
                    )
                )
                continue
            item = self.stage(ref, checksum=checksums.get(ref))
            report.staged.append(item)
            if item.status == "cached":
                report.cache_hits += 1
            elif item.status == "downloaded":
                report.downloads += 1
        pruned_files, pruned_bytes = self.prune_cache()
        report.pruned_files = pruned_files
        report.pruned_bytes = pruned_bytes
        report.invalidated = self.invalidated_cache_hits
        return report

    def _record_checksums(self, record: Any) -> dict[str, str]:
        payload = record.model_dump(mode="json") if hasattr(record, "model_dump") else record
        found: dict[str, str] = {}
        raw_ref = _dotted(payload, "source.raw_metadata.object_ref")
        raw_checksum = _dotted(payload, "source.raw_metadata.sha256")
        if isinstance(raw_ref, str) and isinstance(raw_checksum, str):
            found[raw_ref] = raw_checksum
        for ref in _dotted(payload, "content.media_references") or []:
            if isinstance(ref, dict):
                object_ref = ref.get("object_ref")
                checksum = ref.get("checksum")
                if isinstance(object_ref, str) and isinstance(checksum, str) and checksum:
                    found[object_ref] = checksum
        return found

    def prune_cache(self) -> tuple[int, int]:
        """Drop aged/excess cache entries. Never touches the remote object.

        Returns ``(files_removed, bytes_removed)``. When the policy disables
        pruning (no size budget and no age limit) this is a no-op.
        """
        if not self.policy.pruning_enabled:
            return 0, 0
        if not self.cache_root.exists():
            return 0, 0
        entries: list[tuple[float, Path]] = []
        for path in self.cache_root.rglob("*"):
            if path.is_file() and not path.name.endswith(".part"):
                try:
                    entries.append((path.stat().st_mtime, path))
                except OSError:  # pragma: no cover - racing filesystem
                    continue

        removed = 0
        removed_bytes = 0
        now = time.time()

        if self.policy.max_age_seconds:
            for mtime, path in list(entries):
                if now - mtime <= self.policy.max_age_seconds:
                    continue
                try:
                    size = path.stat().st_size
                    path.unlink()
                    removed += 1
                    removed_bytes += size
                    entries.remove((mtime, path))
                except OSError:  # pragma: no cover
                    continue

        if self.policy.max_cache_bytes is not None:
            total = sum(path.stat().st_size for _, path in entries if path.exists())
            if total > self.policy.max_cache_bytes:
                for _, path in sorted(entries):
                    if total <= self.policy.max_cache_bytes:
                        break
                    try:
                        size = path.stat().st_size
                        path.unlink()
                        total -= size
                        removed += 1
                        removed_bytes += size
                    except OSError:  # pragma: no cover
                        continue

        self._remove_empty_dirs()
        return removed, removed_bytes

    def _remove_empty_dirs(self) -> None:
        for path in sorted(self.cache_root.rglob("*"), reverse=True):
            if path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    continue

    def clear(self) -> None:
        """Remove the whole local cache. Safe: the remote object is untouched."""
        if self.cache_root.exists():
            shutil.rmtree(self.cache_root, ignore_errors=True)
