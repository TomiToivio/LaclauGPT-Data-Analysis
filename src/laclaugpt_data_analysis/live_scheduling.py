"""AI26 live scheduling: publication-time window and modality queues, not scientific labels."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .task_queue.models import ClaimedTask, TaskEnvelope, TaskQueue

# Retain the existing "video" stream name for transport compatibility; it
# carries all declared source attachments, including images and audio.
VIDEO = {"content.media_references.0": {"$exists": True}}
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
    """Two Redis task queues (video + text) for publication-time live scheduling.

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
        """Publish a task envelope to its resolved modality queue."""
        return self.publish_routed(task, self.resolve_route(task))

    def resolve_route(self, task: TaskEnvelope) -> str:
        """Return the modality key ('video' or 'text') for this task envelope."""
        route = self.route(task)
        if route not in self.queues:
            raise ValueError("unsupported live task modality")
        return route

    def publish_routed(self, task: TaskEnvelope, route: str) -> str:
        """Publish a task envelope to the explicitly-specified modality queue."""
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
        """Claim the next available task from any modality queue."""
        return self._claim()

    def reclaim(self, *, min_idle_ms: int) -> ClaimedTask | None:
        """Reclaim an idle task (older than min_idle_ms) from any queue."""
        return self._claim(idle=min_idle_ms)

    def ack(self, message_id: str) -> None:
        """Acknowledge a claimed task by splitting its route:key message_id."""
        route, entry = message_id.split(":", 1)
        self.queues[route].ack(entry)

    def dead_letter(self, task: TaskEnvelope, error: str) -> None:
        """Quarantine a failed task to the modality queue's dead-letter store."""
        self.queues[self.route(task)].dead_letter(task, error)

    def heartbeat(self, **fields: str) -> None:
        """Emit a heartbeat event to all modality queues."""
        for queue in self.queues.values():
            queue.heartbeat(**fields)

    @property
    def quarantined_count(self) -> int:
        """Return the total number of quarantined tasks across all modality queues."""
        return sum(int(getattr(queue, "quarantined_count", 0)) for queue in self.queues.values())
