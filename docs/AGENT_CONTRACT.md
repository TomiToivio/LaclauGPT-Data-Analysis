# Agent request/result contract (issue #602)

The optional agent roles — Discourse Cartographer (`discourse-analyst`), Cyborg Anthropologist
(`cyborg-anthropologist`), Cyborg Theorist (`research-assistant`) — need to ask
each other for work without becoming a second pipeline. This document describes the contract only: the
transport stays the repository's existing one, and nothing in the baseline pipeline imports it.

```
src/laclaugpt_data_analysis/agents/contract.py
```

## What it adds to what already exists

| already there | this contract |
| --- | --- |
| `coordination.MessageEnvelope` + `MessageBus` (Redis/Mongo, reference-only bodies) | `AgentRequest` ↔ `MessageEnvelope` bridge; no new transport |
| `task_queue.TaskEnvelope` (one analysis task per record) | a *role* request: operation from a closed set, deadline, attempt, prompt/model revisions |
| — | `PermissionScope`: which operations a caller may ask for, per project |
| — | bounded delegation (`MAX_DELEGATION_DEPTH`), `AgentResult`, idempotent task/result stores |

## The rules the code enforces

- **A closed operation set.** `analysis.summarize`, `analysis.trends`, `analysis.report_status`,
  `collection.discover`, `collection.submit_urls`, `collection.field_report`, `rag.retrieve`. An unknown
  operation is a contract error, and a request for an operation outside the caller's `PermissionScope`
  is refused **before** it is queued.
- **No cross-project requests.** The scope carries its `project_id`; a scope built for `ep24` cannot be
  used to ask an `ai26` role for anything.
- **Bounded delegation.** `depth` may not exceed `MAX_DELEGATION_DEPTH`, so a role can hand one task to
  a retrieval or collection role and cannot recurse. `delegate()` carries `parent_task_id` and the same
  `correlation_id`, which is what makes a chain readable afterwards.
- **Deadlines are real.** A naive `deadline_at` is refused; an expired request is reported with
  `status="expired"` rather than silently dropped or executed late.
- **Results reference evidence.** `status="ok"` requires a `result_ref` pointing at a durable document;
  any other status requires an `error` that says why.
- **Idempotency lives in the store.** A repeated `idempotency_key` returns the existing task rather than
  creating a second one, a retried result delivery lands on the same task, and a finished task is not
  claimed again. `InMemoryAgentTaskStore` is the reference implementation (and the offline mode);
  `MongoAgentTaskStore` writes `<project>__agent_tasks` with the idempotency key as `_id`.
- **Payloads stay out of the envelope.** A request carries `payload_ref` and the store keeps no corpus
  text — the same rule `MessageEnvelope.validate` already applies to bodies over 64 KiB.
- **`report_ready` is a reference event.** `report_ready_event(...)` publishes the report id, its scope
  and a `result_ref`; never the markdown, never a claim that the narrative *is* evidence.

## Not implemented here, deliberately

- The Redis Streams wiring itself (consumer groups, reclaim, dead letters): `coordination.RedisMessageBus`
  and `task_queue.RedisStreamQueue` already do this for their own envelopes, and this contract is
  designed to be carried by them rather than to replace them. Binding the two is the next slice.
- The role implementations. `analysis.summarize` etc. are names here, not behaviour; the Discourse
  Analyst builds on `periodic_summary.py` and lands separately.
- Cron/systemd scheduling, the availability-aware dispatcher and the Hermes role skills.

## Tests

`tests/test_issue_602_agent_contract.py`: provenance and deadline fields, scope refusal (both for a
missing permission and for an unknown operation), cross-project refusal, bounded delegation, naive
deadline, expiry handling, `result_ref`/`error` requirements, envelope round-trip, idempotent enqueue and
result delivery, finished tasks not being reclaimed, the `report_ready` shape, the Mongo store's
semantics through a fake collection, and the guarantee that no corpus text is stored.
