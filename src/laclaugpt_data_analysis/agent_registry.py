"""Redis liveness registry for the optional Hermes pool."""
from .agent_contract import HEARTBEAT_TTL, PREFIX, Worker, choose_worker


class AgentRegistry:
    def __init__(self, redis_client):
        self.redis = redis_client

    def heartbeat(self, worker: Worker):
        self.redis.set(
            f"{PREFIX}:workers:{worker.instance_id}",
            worker.model_dump_json(), ex=HEARTBEAT_TTL,
        )

    def workers(self):
        from pydantic import ValidationError

        result = []
        for key in self.redis.scan_iter(match=f"{PREFIX}:workers:*", count=100):
            value = self.redis.get(key)
            if value:
                try:
                    result.append(Worker.model_validate_json(value))
                except ValidationError:
                    continue
        return result

    def select(self, request, now):
        return choose_worker(request, self.workers(), now)
