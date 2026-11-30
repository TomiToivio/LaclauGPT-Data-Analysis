# Optional AI26 Hermes agent contract (v1)

Initial implementation for #602, coordinated with Collection #519 and
Visualization #384/#385. No mandatory dependency or import-time network.

- `agent_contract.py`: strict AI26 request and worker models, capability
  and scope-aware selection, heartbeat TTL, fallback decisions.
- `agent_registry.py`: injected Redis client, TTL heartbeats and discovery.
- `agent_task_store.py`: injected Mongo collection, durable idempotency
  and atomic fenced leases, completion, defer and cancel.
- Role and transport skill resources under skills/.
- `agent_daily_summary.py`: deterministic four-window comparison adapter over existing periodic-summary engine..

Use authenticated private Redis/Mongo connections, AI26-only identities,
and private configuration. Redis worker registration is trusted only within
a provisioned service ACL; it is not an authentication mechanism. Task
payloads, result objects and research evidence stay in private durable
storage. Use a distinct collection e.g. ai26__agent_tasks; provision indexes
before use and configure timezone-aware Mongo datetimes.

## Integration still required

These primitives are not a running agent daemon. A supervisor must enforce
per-worker capacity atomically across dispatchers, provide Redis Streams
notification/ack/reclaim and retry/dead-letter scheduling, validate durable
payload ACLs and actual role/skill versions, and invoke the installed Hermes
runtime through its verified isolated execution interface. Do not deploy
as a complete worker yet. Fenced state transitions alone do not guarantee
idempotent external side effects: handlers must use the stable task key.
The periodic-summary engine and RAG remain authoritative; wire the
deterministic daily/rolling baseline tools, report persistence/indexing,
and direct fallback into the existing pipeline before production use.

Synthetic tests cover contract/routing decisions; live Redis/Mongo/Hermes
tests and cross-repository integration are required before closing #602.
