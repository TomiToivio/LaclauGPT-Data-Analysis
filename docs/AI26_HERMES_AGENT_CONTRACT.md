# Optional AI26 Hermes agent contract (v1)

Initial implementation for #602, coordinated with Collection #519 and
Visualization #384/#385. No mandatory dependency or import-time network.

- `agent_contract.py`: strict AI26 request and worker models, capability
  and scope-aware selection, heartbeat TTL, fallback decisions.
- `agent_registry.py`: injected Redis client, TTL heartbeats, discovery and atomic reference-only dispatch.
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

These primitives are not a running agent daemon. A supervisor must provide Redis Streams
consumer-group claim/ack/reclaim and retry/dead-letter scheduling, validate durable
payload ACLs and actual role/skill versions, and invoke the installed Hermes
runtime through its verified isolated execution interface. Do not deploy
as a complete worker yet. Fenced state transitions alone do not guarantee
idempotent external side effects: handlers must use the stable task key.
The periodic-summary engine and RAG remain authoritative; wire the
deterministic daily/rolling baseline tools, report persistence/indexing,
and direct fallback into the existing pipeline before production use.

Synthetic tests cover contract/routing decisions; live Redis/Mongo/Hermes
tests and cross-repository integration are required before closing #602.

## Atomic dispatch

After durable `TaskStore.submit`, reconstruct the request using the returned canonical task ID.
Call `AgentRegistry.dispatch(request, now)` on authenticated standalone Redis. A Lua
operation compares the observed heartbeat, reserves one slot and appends only task ID,
reservation token and boot ID to `laclaugpt:ai26:agents:v1:{instance_id}:requests`.
Duplicate dispatch while a reservation is live returns `already_dispatched`. Capacity is
conservatively bounded by advertised in-flight work plus outstanding reservations.
A worker must resolve the task from Mongo and win the fenced durable claim before executing.
Renew the Redis reservation only after renewing the Mongo lease; release it only with the
exact token after a durable terminal transition. The 60-second reservation expires on
worker loss; expired stream entries must not be executed without a valid durable claim.
A scheduled dispatcher must retry queued/expired-lease work; Redis errors are not agent
results and must route through the existing fallback policy. Redis Cluster is not supported
by these multi-key scripts. Test against a disposable Redis database with
`AI26_TEST_REDIS_URL` before deployment. Consumer groups, worker execution and reconciliation
remain required; this is a dispatch primitive, not a complete service.
