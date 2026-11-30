"""Agent request/result contract (issue #602): typed, bounded, idempotent — no transport of its own.

The cases here are the acceptance items that are testable offline: an operation outside the caller's
scope is refused before it is queued, delegation cannot recurse, an expired deadline is reported as
expired rather than silently dropped, a retried delivery does not double-publish, the payload stays out
of the envelope, and the message bridge round-trips through the repository's existing envelope.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from laclaugpt_data_analysis.agents import (
    AGENT_OPERATIONS,
    CONTRACT_VERSION,
    MAX_DELEGATION_DEPTH,
    AgentContractError,
    AgentRequest,
    AgentResult,
    InMemoryAgentTaskStore,
    MongoAgentTaskStore,
    new_request,
    report_ready_event,
    role_scope,
)


def _scope(*operations: str):
    return role_scope("ai26", operations or ("analysis.summarize",))


def _request(**overrides):
    kwargs = {
        "project_id": "ai26",
        "caller": "research-assistant",
        "target": "discourse-analyst",
        "operation": "analysis.summarize",
        "permissions": _scope("analysis.summarize", "analysis.trends"),
    }
    kwargs.update(overrides)
    return new_request(**kwargs)


def test_a_request_carries_its_provenance_and_a_deadline() -> None:
    request = _request(
        model_revision="gemma4:12b@sha", prompt_revision="p7", config_revision="abc123"
    )
    assert request.contract_version == CONTRACT_VERSION
    assert request.operation in AGENT_OPERATIONS
    assert request.deadline_at > datetime.now(UTC)
    assert request.model_revision.startswith("gemma4")
    # The corpus body never travels with the request: a durable reference does.
    assert request.payload_ref == ""


def test_an_operation_outside_the_scope_is_refused_at_construction() -> None:
    with pytest.raises(AgentContractError, match="outside the caller's permission scope"):
        _request(operation="collection.submit_urls")
    # A read-only role cannot ask a collection role to write, even though the operation exists.
    with pytest.raises(AgentContractError, match="outside the caller's permission scope"):
        _request(operation="rag.retrieve")


def test_an_unknown_operation_or_role_is_a_contract_error_not_a_runtime_surprise() -> None:
    with pytest.raises(AgentContractError, match="unknown agent operation"):
        _request(operation="analysis.do_everything")
    with pytest.raises(AgentContractError, match="unknown agent role"):
        _request(target="chief-vibes-officer")


def test_permissions_cannot_cross_a_project_boundary() -> None:
    other = role_scope("ep24", ("analysis.summarize",))
    with pytest.raises(AgentContractError, match="another project"):
        _request(permissions=other)


def test_an_unknown_scope_operation_fails_at_startup_not_mid_run() -> None:
    with pytest.raises(AgentContractError, match="unknown agent operation"):
        role_scope("ai26", ("analysis.imagine",))


def test_delegation_is_bounded_and_carries_lineage() -> None:
    parent = _request()
    child = parent.delegate(
        target="cyborg-anthropologist",
        operation="collection.discover",
        permissions=role_scope("ai26", ("collection.discover",)),
    )
    assert child.parent_task_id == parent.task_id
    assert child.depth == parent.depth + 1
    assert child.correlation_id == parent.correlation_id
    assert child.caller == parent.target

    grandchild = child.model_copy(update={"depth": MAX_DELEGATION_DEPTH + 1})
    with pytest.raises(AgentContractError, match="delegation depth"):
        grandchild.validate_request()


def test_a_naive_deadline_is_not_a_deadline() -> None:
    request = _request().model_copy(update={"deadline_at": datetime(2026, 11, 30, 12, 0, 0)})
    with pytest.raises(AgentContractError, match="timezone-aware"):
        request.validate_request()


def test_an_expired_request_is_reported_as_expired_not_executed() -> None:
    request = _request(timeout_seconds=1, now=datetime.now(UTC) - timedelta(minutes=5))
    assert request.expired() is True
    result = AgentResult(
        project_id="ai26",
        task_id=request.task_id,
        correlation_id=request.correlation_id,
        operation=request.operation,
        target=request.target,
        status="expired",
        error="deadline passed before a worker claimed the request",
    ).validate_result()
    assert result.status == "expired"


def test_a_successful_result_must_reference_durable_evidence() -> None:
    with pytest.raises(AgentContractError, match="durable result document"):
        AgentResult(
            project_id="ai26",
            task_id="t",
            correlation_id="c",
            operation="analysis.summarize",
            target="discourse-analyst",
            status="ok",
        ).validate_result()
    failing = AgentResult(
        project_id="ai26",
        task_id="t",
        correlation_id="c",
        operation="analysis.summarize",
        target="discourse-analyst",
        status="failed",
    )
    with pytest.raises(AgentContractError, match="must say why"):
        failing.validate_result()


def test_the_request_round_trips_through_the_existing_message_envelope() -> None:
    request = _request(payload_ref="ai26://agent-payloads/abc", model_revision="qwen3.8:27b@sha")
    message = request.to_message(run_id="run-1")
    assert message.recipient == request.target
    assert message.payload_ref == request.payload_ref
    assert message.message_type == "agent-request:analysis.summarize"
    # The envelope stays reference-only; the contract fields are what travel in the body.
    assert message.body and "permitted_operations" in message.body

    restored = AgentRequest.from_message(message)
    assert restored.task_id == request.task_id
    assert restored.operation == request.operation
    assert restored.model_revision == request.model_revision
    assert restored.permissions.operations == request.permissions.operations


def test_a_repeated_idempotency_key_does_not_create_a_second_task() -> None:
    store = InMemoryAgentTaskStore()
    request = _request(idempotency_key="daily-summary:2026-11-30")
    first, created_first = store.enqueue(request)
    second, created_second = store.enqueue(request)
    assert created_first is True and created_second is False
    assert first.request.task_id == second.request.task_id
    assert len(store.tasks) == 1


def test_a_retried_result_delivery_lands_on_the_same_task_instead_of_double_publishing() -> None:
    store = InMemoryAgentTaskStore()
    request = _request()
    store.enqueue(request)
    assert store.claim(request.task_id) is not None
    result = AgentResult(
        project_id="ai26",
        task_id=request.task_id,
        correlation_id=request.correlation_id,
        operation=request.operation,
        target=request.target,
        status="ok",
        result_ref="ai26__periodic_summaries:2026-11-30",
    )
    task = store.complete(result, idempotency_key=request.idempotency_key)
    assert task.state == "done"
    again = store.complete(result, idempotency_key=request.idempotency_key)
    assert again.result == task.result
    assert store.status(project_id="ai26", task_id=request.task_id).state == "done"
    # A different project cannot read the task, even with the exact task id.
    assert store.status(project_id="ep24", task_id=request.task_id) is None


def test_completing_an_unknown_task_is_refused() -> None:
    store = InMemoryAgentTaskStore()
    result = AgentResult(
        project_id="ai26",
        task_id="ghost",
        correlation_id="ghost",
        operation="analysis.summarize",
        target="discourse-analyst",
        status="ok",
        result_ref="somewhere",
    )
    with pytest.raises(AgentContractError, match="no task for idempotency key"):
        store.complete(result, idempotency_key="missing")


def test_a_finished_task_is_not_claimed_again() -> None:
    store = InMemoryAgentTaskStore()
    request = _request()
    store.enqueue(request)
    assert store.claim(request.task_id) is not None
    store.complete(
        AgentResult(
            project_id="ai26",
            task_id=request.task_id,
            correlation_id=request.correlation_id,
            operation=request.operation,
            target=request.target,
            status="ok",
            result_ref="ai26__periodic_summaries:2026-11-30",
        ),
        idempotency_key=request.idempotency_key,
    )
    assert store.claim(request.task_id) is None


def test_report_ready_is_a_reference_event_not_the_report_text() -> None:
    event = report_ready_event(
        project_id="ai26",
        report_id="periodic:ai26:2026-11-30",
        scope={"arena": "elites", "window": "2026-11-30"},
        result_ref="ai26__periodic_summaries:2026-11-30",
        produced_by="discourse-analyst",
    )
    assert event["event"] == "report_ready"
    assert "markdown" not in event and "text" not in event
    with pytest.raises(AgentContractError):
        report_ready_event(
            project_id="ai26", report_id="", scope={}, result_ref="x", produced_by="y"
        )


class _FakeCollection:
    """Enough of the pymongo surface for the store's own queries, without a server."""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def insert_one(self, document: dict) -> None:
        if document["_id"] in self.rows:
            raise RuntimeError("duplicate key")
        self.rows[document["_id"]] = dict(document)

    def find_one(self, query: dict) -> dict | None:
        for row in self.rows.values():
            if all(row.get(key) == value for key, value in query.items()):
                return dict(row)
        return None

    def find_one_and_update(self, query: dict, update: dict) -> dict | None:
        row = self.find_one(query)
        if row is None:
            return None
        stored = self.rows[row["_id"]]
        stored.update(update.get("$set", {}))
        for key, value in (update.get("$inc") or {}).items():
            stored[key] = stored.get(key, 0) + value
        return dict(stored)


def test_the_mongo_store_keeps_the_same_idempotency_and_status_semantics() -> None:
    store = MongoAgentTaskStore(_FakeCollection())
    request = _request(idempotency_key="daily-summary:mongo")
    _, created_first = store.enqueue(request)
    _, created_second = store.enqueue(request)
    assert created_first is True and created_second is False

    assert store.claim("not-a-task") is None
    task = store.claim(request.task_id)
    assert task is not None and task.attempts == 1

    result = AgentResult(
        project_id="ai26",
        task_id=request.task_id,
        correlation_id=request.correlation_id,
        operation=request.operation,
        target=request.target,
        status="ok",
        result_ref="ai26__periodic_summaries:2026-11-30",
    )
    done = store.complete(result, idempotency_key=request.idempotency_key)
    assert done.state == "done"
    assert store.status(project_id="ai26", task_id=request.task_id).result.status == "ok"
    assert store.status(project_id="ep24", task_id=request.task_id) is None


def test_the_store_never_holds_corpus_text() -> None:
    collection = _FakeCollection()
    store = MongoAgentTaskStore(collection)
    store.enqueue(_request(idempotency_key="k", payload_ref="ai26://agent-payloads/xyz"))
    stored = next(iter(collection.rows.values()))
    assert stored["payload_ref"] == "ai26://agent-payloads/xyz"
    assert "body" not in stored and "text" not in stored
