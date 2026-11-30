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

## Dispatch and fallback

`agent_dispatch.dispatch()` is the entry point that ties the contract together: it asks the registry for a
compatible live worker, makes the task durable in `TaskStore`, and only then publishes a reference-only
notification. Callers pass `registry=None` to switch the optional pool off; that path is asserted in tests
by making every collaborator raise on contact, because the baseline pipeline must run identically with and
without agents.

A missing worker is not an error. `fallback()` decides what the caller does next:

| operation | no worker available | caller behaviour |
| --- | --- | --- |
| `rag.retrieve` | `direct_rag` | use the existing retrieval backend |
| `collection.discover`, `collection.submit_urls`, anything with `scheduled=True` | `defer_one_hour` | leave it queued, try next cycle |
| `analysis.summarize`, `research.answer` (interactive) | `unavailable` | report that no agent is free |

Capacity is checked in `TaskStore.claim()` against **live leases**, not against the `in_flight` the worker
last advertised: a heartbeat is up to 15 s stale and says nothing about what the worker holds right now.
This bounds over-allocation in the normal case, where one claim loop runs per worker instance. It is *not*
atomic against two concurrent claims from the same instance — that needs per-worker slot records, listed
below.

## Integration still required

These primitives are not a running agent daemon. A supervisor must make
per-worker capacity atomic across concurrent claims with per-worker slot
records (live-lease counting at claim bounds the common case but is a
read-then-write; two simultaneous claims by one instance can both pass),
provide Redis Streams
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
