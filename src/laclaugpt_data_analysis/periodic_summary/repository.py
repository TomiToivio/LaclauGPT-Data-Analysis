"""Persistence for periodic discourse summaries (dated JSON files on disk)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..storage import RecordStore
from .models import PeriodicDiscourseSummary, SummaryScope


class PeriodicSummaryRepository:
    """Persist summary payloads through the existing RecordStore abstraction."""

    def __init__(self, store: RecordStore):
        self.store = store

    @staticmethod
    def _encode(summary: PeriodicDiscourseSummary) -> dict[str, Any]:
        return {
            "id": summary.id,
            "project_id": summary.project_id,
            "scope_key": summary.scope.key,
            "window_start": summary.window_start.isoformat(),
            "window_end": summary.window_end.isoformat(),
            "payload_json": summary.model_dump_json(),
        }

    @staticmethod
    def _decode(row: dict[str, Any]) -> PeriodicDiscourseSummary | None:
        payload = row.get("payload_json")
        if not payload:
            return None
        try:
            return PeriodicDiscourseSummary.model_validate_json(str(payload))
        except Exception:
            return None

    def read(self) -> list[PeriodicDiscourseSummary]:
        return [item for row in self.store.read() if (item := self._decode(row)) is not None]

    def save(self, summary: PeriodicDiscourseSummary) -> None:
        existing = {item.id: item for item in self.read()}
        existing[summary.id] = summary
        self.store.write(self._encode(item) for item in existing.values())

    def latest(
        self,
        project_id: str,
        scope: SummaryScope | None = None,
        *,
        before: datetime | None = None,
    ) -> PeriodicDiscourseSummary | None:
        wanted = (scope or SummaryScope()).key
        candidates = [
            item
            for item in self.read()
            if item.project_id == project_id
            and item.scope.key == wanted
            and (before is None or item.window_end <= before)
        ]
        return max(candidates, key=lambda item: item.window_end, default=None)

    def history(
        self,
        project_id: str,
        scope: SummaryScope | None = None,
        *,
        before: datetime | None = None,
        limit: int = 7,
    ) -> list[PeriodicDiscourseSummary]:
        wanted = (scope or SummaryScope()).key
        items = [
            item
            for item in self.read()
            if item.project_id == project_id
            and item.scope.key == wanted
            and (before is None or item.window_end <= before)
        ]
        items.sort(key=lambda item: item.window_end, reverse=True)
        return items[: max(0, limit)]
