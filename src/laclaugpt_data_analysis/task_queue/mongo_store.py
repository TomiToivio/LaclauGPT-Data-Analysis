"""MongoDB-backed durable task result and failure history.

This is the distributed option: every worker in a run writes into the same
project/run-scoped collections, and a unique index on
``(project_id, run_id, idempotency_key)`` is what makes a second write of the
same task a duplicate rather than a second row.
"""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any, Mapping

from ..mongo_write import without_immutable_id
from ..storage import mongo_client
from ..timequery import now_utc
from .models import (
    TaskEnvelope,
    bounded_failure_diagnostics,
    result_matches_fingerprint,
    result_supersedes_fingerprint,
)


class MongoTaskStore:
    """Durable distributed result/failure history with canonical source identity."""

    def __init__(
        self,
        mongo_url: str,
        *,
        database: str,
        result_collection: str,
        failure_collection: str,
        project_id: str,
        run_id: str,
    ) -> None:
        client = mongo_client(mongo_url)
        db = client[database]
        self.results = db[result_collection]
        self.failures = db[failure_collection]
        self.project_id = project_id
        self.run_id = run_id
        self.results.create_index(
            [("project_id", 1), ("run_id", 1), ("idempotency_key", 1)],
            unique=True,
            name="analysis_result_idempotency",
        )
        self.results.create_index(
            [("project_id", 1), ("run_id", 1), ("source_url", 1)],
            name="analysis_result_source_url",
        )
        # #862: the canonical selector is "the row for this source_url that nothing supersedes", so the
        # supersession marker is part of the index rather than a post-filter over every row for the URL.
        self.results.create_index(
            [("project_id", 1), ("run_id", 1), ("source_url", 1), ("superseded_by", 1)],
            name="analysis_result_current",
        )
        self.failures.create_index(
            [("project_id", 1), ("run_id", 1), ("idempotency_key", 1)],
            name="analysis_failure_idempotency",
        )
        self.failures.create_index(
            [("project_id", 1), ("run_id", 1), ("source_url", 1)],
            name="analysis_failure_source_url",
        )

    def has_result(self, idempotency_key: str, fingerprint: str = "") -> bool:
        document = self.results.find_one(
            {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "idempotency_key": idempotency_key,
            },
            {"_id": 0, "generation_fingerprint": 1},
        )
        if document is None:
            return False
        return result_matches_fingerprint(document, fingerprint)

    def has_terminal_failure(self, idempotency_key: str) -> bool:
        return (
            self.failures.find_one(
                {
                    "project_id": self.project_id,
                    "run_id": self.run_id,
                    "idempotency_key": idempotency_key,
                    "terminal": True,
                    "rearmed_at": {"$exists": False},
                },
                {"_id": 1},
            )
            is not None
        )

    def rearm_terminal_failure(self, idempotency_key: str) -> int:
        result = self.failures.update_many(
            {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "idempotency_key": idempotency_key,
                "terminal": True,
                "rearmed_at": {"$exists": False},
            },
            {"$set": {"rearmed_at": time.time()}},
        )
        return int(result.modified_count)

    def rearm_terminal_failure_if_budget_increased(
        self, idempotency_key: str, current_ceiling: int
    ) -> int:
        if current_ceiling < 1:
            return 0
        result = self.failures.update_many(
            {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "idempotency_key": idempotency_key,
                "terminal": True,
                "rearmed_at": {"$exists": False},
                "terminal_reason": "unanalysable_within_budget",
                "output_budget_tokens": {"$lt": current_ceiling},
            },
            {"$set": {"rearmed_at": time.time()}},
        )
        return int(result.modified_count)

    def failure_summary(self) -> dict[str, int]:
        base = {"project_id": self.project_id, "run_id": self.run_id}
        events = int(self.failures.count_documents(base))
        distinct = len(self.failures.distinct("idempotency_key", base))
        terminal_query = {**base, "terminal": True, "rearmed_at": {"$exists": False}}
        terminal = len(self.failures.distinct("idempotency_key", terminal_query))
        return {"events": events, "distinct": distinct, "terminal": terminal}

    def write_result(
        self,
        task: TaskEnvelope,
        result: Mapping[str, Any],
        provenance: Mapping[str, Any],
        *,
        fingerprint: str = "",
    ) -> bool:
        try:
            from pymongo.errors import DuplicateKeyError
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("pymongo is required for MongoTaskStore") from exc
        source_url = str(task.record_ref or result.get("source_url") or "").strip()
        if not source_url:
            raise ValueError("analysis result cannot be persisted without canonical source_url")
        document = {
            "project_id": self.project_id,
            "run_id": self.run_id,
            "idempotency_key": task.idempotency_key,
            "source_url": source_url,
            "result": dict(result),
            "provenance": dict(provenance),
            "generation_fingerprint": fingerprint,
            # #504: a BSON datetime, not an epoch float - a float field silently matches nothing
            # against a datetime range query, which makes a stalled pipeline look like a quiet hour.
            "created_at": now_utc(),
        }

        # #862: a task whose key differs but whose source_url is the same used to append a second row that
        # claimed to be equally current. 6,409 rows described 4,622 documents that way, so every count over
        # the collection was 38.7 % high. A row is now superseded explicitly and the previous one survives as
        # history: an audit trail matters more than a tidy collection for a research corpus.
        current = self.results.find_one(
            {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "source_url": source_url,
                "superseded_by": {"$exists": False},
            },
            {"_id": 1, "idempotency_key": 1, "generation_fingerprint": 1},
        )
        superseded_id = None
        if (
            current is not None
            and str(current.get("idempotency_key") or "") != task.idempotency_key
        ):
            if not result_supersedes_fingerprint(current, fingerprint):
                return False
            superseded_id = current["_id"]
            document["supersedes"] = superseded_id

        try:
            # `dict(document)` is not cosmetic: pymongo adds `_id` to the caller's dict while
            # encoding the insert, and it does so *before* the server rejects a duplicate. If the
            # same dict were handed to `replace_one`, it would carry a freshly generated `_id`
            # that differs from the stored document's, and MongoDB refuses the replacement with
            # code 66 ("the (immutable) field '_id' was found to have been altered") — discarding
            # a finished analysis. Observed live on Laskin 2026-11-22 at 19:10 and 19:16.
            inserted = self.results.insert_one(
                {key: value for key, value in document.items() if key != "supersedes"}
                if superseded_id is None
                else dict(document)
            )
        except DuplicateKeyError:
            query = {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "idempotency_key": task.idempotency_key,
            }
            stored = self.results.find_one(query, {"_id": 0, "generation_fingerprint": 1})
            if not result_supersedes_fingerprint(stored, fingerprint):
                return False
            # Keep the existing document's identity: a replacement may not carry `_id` at all. This is the
            # same-task re-run path, and it deliberately stays in place so a re-run adds no new current row.
            replacement = {key: value for key, value in document.items() if key != "supersedes"}
            self.results.replace_one(query, without_immutable_id(replacement))
            return True

        if superseded_id is not None:
            # Mark after the insert: if the process dies between the two, the old row is still current and the
            # selector (newest-first) returns exactly one - a recoverable duplicate rather than a lost source.
            self.results.update_one(
                {"_id": superseded_id}, {"$set": {"superseded_by": inserted.inserted_id}}
            )
        return True

    # ------------------------------------------------------------------ current rows (#862) --
    def current_result(
        self,
        source_url: str,
        *,
        run_id: str | None = None,
        projection: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """The one row that is current for ``source_url``.

        Every reader that counts or joins analyses must use this (or ``current_results``) instead of summing the
        collection: superseded rows are history, and counting them inflates every total.
        """
        query: dict[str, Any] = {
            "project_id": self.project_id,
            "source_url": source_url,
            "superseded_by": {"$exists": False},
        }
        if run_id is not None:
            query["run_id"] = run_id
        cursor = (
            self.results.find(query, projection).sort([("created_at", -1), ("_id", -1)]).limit(1)
        )
        rows = list(cursor)
        return rows[0] if rows else None

    def current_results(
        self,
        *,
        run_id: str | None = None,
        projection: Mapping[str, Any] | None = None,
        limit: int = 0,
    ) -> list[dict[str, Any]]:
        """Every current row, one per ``source_url``, newest first."""
        query: dict[str, Any] = {
            "project_id": self.project_id,
            "superseded_by": {"$exists": False},
        }
        if run_id is not None:
            query["run_id"] = run_id
        cursor = self.results.find(query, projection).sort([("created_at", -1), ("_id", -1)])
        if limit:
            cursor = cursor.limit(limit)
        return list(cursor)

    def count_current(self, *, run_id: str | None = None) -> int:
        query: dict[str, Any] = {
            "project_id": self.project_id,
            "superseded_by": {"$exists": False},
        }
        if run_id is not None:
            query["run_id"] = run_id
        return int(self.results.count_documents(query))

    def duplicate_current_count(self, *, run_id: str | None = None) -> int:
        """How many ``source_url`` values currently have more than one unsuperseded row.

        Non-zero means the write path and a crash, or a backfill that never ran, left the collection ambiguous.
        The selector still returns one row, so readers stay correct; this number says whether the store needs
        the backfill.
        """
        match: dict[str, Any] = {
            "project_id": self.project_id,
            "superseded_by": {"$exists": False},
        }
        if run_id is not None:
            match["run_id"] = run_id
        pipeline = [
            {"$match": match},
            {"$group": {"_id": "$source_url", "rows": {"$sum": 1}}},
            {"$match": {"rows": {"$gt": 1}}},
            {"$count": "duplicates"},
        ]
        rows = list(self.results.aggregate(pipeline))
        return int(rows[0]["duplicates"]) if rows else 0

    def backfill_supersession(self, *, dry_run: bool = True) -> dict[str, int]:
        """Mark every surplus current row as superseded, keeping the newest per ``source_url``.

        Written for the 1,787 surplus rows measured on 2026-12-07. ``dry_run`` is the default because this
        rewrites a research collection: the caller must look at the counts before changing them.
        """
        match = {"project_id": self.project_id, "superseded_by": {"$exists": False}}
        pipeline = [
            {"$match": match},
            {"$sort": {"created_at": -1, "_id": -1}},
            {
                "$group": {
                    "_id": "$source_url",
                    "ids": {"$push": "$_id"},
                    "rows": {"$sum": 1},
                }
            },
            {"$match": {"rows": {"$gt": 1}}},
        ]
        stats = {"sources_checked": 0, "sources_with_surplus": 0, "rows_superseded": 0}
        for group in self.results.aggregate(pipeline):
            stats["sources_checked"] += 1
            surplus = group["ids"][1:]
            if not surplus:
                continue
            stats["sources_with_surplus"] += 1
            stats["rows_superseded"] += len(surplus)
            if dry_run:
                continue
            keeper = group["ids"][0]
            self.results.update_many({"_id": {"$in": surplus}}, {"$set": {"superseded_by": keeper}})
        stats["dry_run"] = 1 if dry_run else 0
        return stats

    def has_capacity_deferral(self, idempotency_key: str, *, within_minutes: int) -> bool:
        """Whether this document was refused for want of provider capacity within the window (#569).

        The seed pass asks before publishing, so a task that has already paid the scheduler timeout is
        not put back at the head of the queue for every cycle of an outage.
        """
        since = now_utc() - timedelta(minutes=max(within_minutes, 1))
        return (
            self.failures.find_one(
                {
                    "idempotency_key": idempotency_key,
                    "capacity_unavailable": True,
                    "created_at": {"$gte": since},
                },
                {"_id": 1},
            )
            is not None
        )

    def write_failure(
        self,
        task: TaskEnvelope,
        error: str,
        provenance: Mapping[str, Any],
        diagnostics: Mapping[str, Any] | None = None,
        *,
        terminal: bool = False,
    ) -> None:
        self.failures.insert_one(
            {
                "project_id": self.project_id,
                "run_id": self.run_id,
                "task_id": task.task_id,
                "idempotency_key": task.idempotency_key,
                "source_url": task.record_ref,
                "attempt": task.attempt,
                "error": error,
                "provenance": dict(provenance),
                "terminal": terminal,
                # #569: an explicit flag beats a regex over the error string when a later cycle asks
                # "did the provider refuse this document recently?".
                "capacity_unavailable": bool((diagnostics or {}).get("capacity_unavailable")),
                **bounded_failure_diagnostics(diagnostics),
                # #504: use BSON datetime so standard range queries can find failures.
                "created_at": now_utc(),
            }
        )
