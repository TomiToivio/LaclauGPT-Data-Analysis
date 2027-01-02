"""Collection -> Analysis handoff: the ready query, the Mongo collection handoff and its media/codebook/provenance helpers."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from .. import tiktok_pilot
from ..ai26_relevance import RelevanceLedger
from ..canonical import CanonicalRecord
from ..canonical_pipeline import PipelineContext
from ..config import Settings
from ..live_scheduling import recent_query
from ..relevance_gate import RelevanceGate
from ..schema_version import preserve_undeclared_source_keys
from ..staging import (
    MediaStager,
    StagingPolicy,
)
from ..storage import artifact_store, mongo_client
from ..task_queue import (
    TaskEnvelope,
)
from .manifest import _int_env, collection_records_name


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
        self.claim_order = (
            str(
                getattr(settings, "claim_order", None)
                or os.environ.get("LACLAUGPT_CLAIM_ORDER", "priority")
            )
            .strip()
            .casefold()
        )
        #: 0 disables the window. Issue #775: do not process posts older than a week when the backlog
        #: is large; the number is a deployment decision, so it is configuration rather than a constant.
        #: Video-capable hosts claim everything; text-only hosts refuse media work (#775).
        self.media_capability = (
            str(
                getattr(settings, "media_capability", None)
                or os.environ.get("LACLAUGPT_MEDIA_CAPABILITY", "video")
            )
            .strip()
            .casefold()
        )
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
            sorted(
                {part.strip().casefold() for part in str(raw_excluded).split(",") if part.strip()}
            )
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
        self.collection_id = (os.environ.get("LACLAUGPT_COLLECTION_ID", "") or "").strip() or None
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
        if (
            envelope.get("collection_id") == tiktok_pilot.SAMPLE
            or row.get("collection_id") == tiktok_pilot.SAMPLE
        ):
            clean.setdefault("source", {}).setdefault("extensions", {})["collection_id"] = (
                tiktok_pilot.SAMPLE
            )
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
        return (
            self.collection.find_one(
                recent_query(
                    tiktok_pilot.scoped_query(
                        {
                            **ready_handoff_query(
                                project_id=self.project_id,
                                not_before=self.not_before,
                                platform=self.platform,
                                before=self.before,
                                collection_id=getattr(self, "collection_id", None),
                                min_text_chars=getattr(self, "min_text_chars", 0),
                            ),
                            "source_url": task.record_ref,
                            "handoff.handoff_key": task.idempotency_key,
                        },
                        task.run_id,
                    ),
                    now=datetime.now(timezone.utc),
                    route=route,
                ),
                {"_id": 1},
            )
            is not None
        )

    def ready_handoffs(
        self, run_id: str, *, limit: int, offset: int = 0, platform: str | None = None
    ) -> list[dict[str, Any]]:
        if limit < 1:
            return []
        platform = self.platform if platform is None else platform
        query = tiktok_pilot.scoped_query(
            ready_handoff_query(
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
            ),
            run_id,
        )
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
            *(
                str(name).strip().casefold()
                for name in (exclude_platforms or ())
                if str(name).strip()
            ),
            *(getattr(self, "claim_exclude_platforms", ()) or ()),
        }
        cursor = (
            self.collection.find(
                tiktok_pilot.scoped_query(
                    ready_handoff_query(
                        project_id=self.project_id,
                        run_id=run_id,
                        not_before=self.not_before,
                        platform=platform,
                        exclude_platforms=sorted(excluded),
                        step0_required=getattr(self, "step0_required", False),
                        collection_id=getattr(self, "collection_id", None),
                        min_text_chars=getattr(self, "min_text_chars", 0),
                    ),
                    run_id,
                ),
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
