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

## Claim priority and the laptop rule

Every `Worker` advertises `claim_priority` (0–100). Selection takes the highest
priority first and only then balances by utilisation, so an always-on machine
claims before a slower one. The convention is:

| machine | class | claim_priority |
| --- | --- | --- |
| Laskin | linux-server | 100 |
| NooPunk | laptop (interactive workstation) | 50 |
| research laptop (WSL) | laptop | 0 |

The laptop is therefore a **last resort**: it receives work only when every
higher-priority machine is busy or offline. "Online" is not a separate flag —
a worker proves it is online by heartbeating, and a laptop that goes offline
stops heartbeating and drops out of selection after `HEARTBEAT_TTL` (60 s).
It can never claim while offline, and it never takes work a server or
workstation could have processed.

## Dispatch and fallback

`agent_dispatch.dispatch()` is the entry point that ties the contract together: it asks the registry for a
compatible live worker, makes the task durable in `TaskStore`, and calls the atomic
`AgentRegistry.dispatch()` reservation/notification operation. Scheduled tasks are persisted first,
even if Redis is unavailable. No separate `publish` callback is accepted; migrate preliminary callers
to the shared registry. Callers pass `registry=None` to switch the optional pool off; that path is asserted in tests
by making every collaborator raise on contact, because the baseline pipeline must run identically with and
without agents.

A missing worker is not an error. `fallback()` decides what the caller does next:

| operation | no worker available | caller behaviour |
| --- | --- | --- |
| `rag.retrieve` | `direct_rag` | use the existing retrieval backend |
| `collection.discover`, `collection.submit_urls`, anything with `scheduled=True` | `defer_one_hour` | persist the original task, retry in one hour |
| `analysis.summarize`, `research.answer` (interactive) | `unavailable` | report that no agent is free |

Capacity is checked in `TaskStore.claim()` against **live leases**, not against the `in_flight` the worker
last advertised: a heartbeat is up to 15 s stale and says nothing about what the worker holds right now.
This bounds over-allocation in the normal case, where one claim loop runs per worker instance. It is *not*
atomic against two concurrent claims from the same instance — that needs per-worker slot records, listed
below.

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

## Scheduled recovery cycle

Call `agent_dispatch.retry_due(registry=registry, store=store, now=aware_utc_now)`
from the supervised dispatcher on a bounded schedule. Only explicitly retry-enabled
AI26 tasks whose next attempt is due or whose durable lease expired are scanned.
The same original task ID, payload reference and deadline are reused; duplicate
submissions do not invent new tasks. When the pool is unavailable, queued or expired
leases are deferred by one hour with a conditional update; work with insufficient
deadline or exhausted attempts is not reported as successfully deferred. Existing
pre-retry documents have no retry flag and are not silently opted into recovery.
Interactive absence uses the existing local RAG or unavailable response. A successful
existing durable result is reported as `completed`, not a fresh agent execution.
The scheduler is a bounded callable, not an installed cron job or autonomous daemon.
