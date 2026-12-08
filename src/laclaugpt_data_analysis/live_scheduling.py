"""AI26 live scheduling: publication-time window and modality queues, not scientific labels."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .task_queue.models import ClaimedTask, TaskEnvelope, TaskQueue

VIDEO = {
    "content.media_references": {
        "$elemMatch": {
            "$or": [
                {field: {"$regex": "video|movie|clip", "$options": "i"}}
                for field in ("kind", "media_type", "metadata.mime_type")
            ]
        }
    }
}
TEXT = {"content.media_references.0": {"$exists": False}}
NEWEST_SORT = [("handoff.published_at", -1), ("source_url", 1)]


def recent_query(query: dict[str, Any], *, now: datetime, route: str) -> dict[str, Any]:
    """Keep the original publication floor and upper bound; exclude unknown dates."""
    if route not in {"video", "text"}:
        raise ValueError("unknown AI26 live route")
    floor = (now.astimezone(timezone.utc) - timedelta(days=7)).isoformat()
    return {
        "$and": [
            query,
            {"handoff.published_at": {"$gte": floor, "$lte": now.isoformat()}},
            VIDEO if route == "video" else TEXT,
        ]
    }


class ModalityQueue:
    """Two existing Redis transports, ordered video then text when supported.

    One queue per modality is shared by eligible hosts. No task schema or
    canonical result identity changes. Retry publication uses the same route.
    """

    def __init__(
        self, text: TaskQueue, video: TaskQueue | None, route: Callable[[TaskEnvelope], str]
    ) -> None:
        self.queues = {"text": text}
        if video is not None:
            self.queues = {"video": video, "text": text}
        self.route = route

    def publish(self, task: TaskEnvelope) -> str:
        return self.publish_routed(task, self.resolve_route(task))

    def resolve_route(self, task: TaskEnvelope) -> str:
        route = self.route(task)
        if route not in self.queues:
            raise ValueError("unsupported live task modality")
        return route

    def publish_routed(self, task: TaskEnvelope, route: str) -> str:
        return self.queues[route].publish(task)

    def _claim(self, *, idle: int | None = None) -> ClaimedTask | None:
        for route, queue in self.queues.items():
            item = queue.claim() if idle is None else queue.reclaim(min_idle_ms=idle)
            if item is None and idle is not None and route == "video":
                item = queue.claim()
            if item is not None:
                return ClaimedTask(f"{route}:{item.message_id}", item.task)
        return None

    def claim(self) -> ClaimedTask | None:
        return self._claim()

    def reclaim(self, *, min_idle_ms: int) -> ClaimedTask | None:
        return self._claim(idle=min_idle_ms)

    def ack(self, message_id: str) -> None:
        route, entry = message_id.split(":", 1)
        self.queues[route].ack(entry)

    def dead_letter(self, task: TaskEnvelope, error: str) -> None:
        self.queues[self.route(task)].dead_letter(task, error)

    def heartbeat(self, **fields: str) -> None:
        for queue in self.queues.values():
            queue.heartbeat(**fields)

    @property
    def quarantined_count(self) -> int:
        return sum(int(getattr(queue, "quarantined_count", 0)) for queue in self.queues.values())
