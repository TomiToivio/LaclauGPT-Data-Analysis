"""Typed agent request/result contract for the optional AI26 agent roles (issue #602).

The Analysis repository already has a transport (``coordination.MessageEnvelope`` + ``MessageBus``) and a
per-record task queue (``task_queue``). Neither carries what an *agent* request needs: an operation from
a closed set, a deadline, an attempt counter, the model/prompt revisions that produced the answer, and a
permission scope that decides which operations the caller may even ask for.

This module is that contract, and only that contract. It adds no transport: ``AgentRequest`` converts to
and from the existing ``MessageEnvelope``, so the Redis/Mongo adapters stay the ones the repo already
runs. Payloads never travel in the envelope — a request carries a ``payload_ref`` and the store keeps the
body durably, which is the same rule ``MessageEnvelope.validate`` enforces for 64 KiB bodies.

Three properties are enforced rather than documented:

* **The operation must be in the caller's scope.** A request for an operation outside
  ``permissions`` is refused at construction time, not at the far end of a queue.
* **Delegation is bounded.** ``depth`` is checked against the contract's limit, so a role cannot
  forward work indefinitely; the shared architecture asks for exactly this to avoid recursive deadlock.
* **Idempotency is the store's job.** A repeated ``idempotency_key`` returns the existing task instead of
  creating a second one, and a result is written once — a retried delivery cannot double-publish.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Mapping, Protocol, Sequence

from pydantic import BaseModel, ConfigDict, Field

from ..coordination import MessageEnvelope

CONTRACT_VERSION = "1.0.0"

#: Operations an agent role may be asked to perform. A closed set on purpose: an unknown operation is a
#: configuration error, not something to interpret generously at runtime.
AGENT_OPERATIONS: tuple[str, ...] = (
    "analysis.summarize",
    "analysis.trends",
    "analysis.report_status",
    "collection.discover",
    "collection.submit_urls",
    "collection.field_report",
    "rag.retrieve",
)

#: Roles that may be addressed. Hermes is the execution harness; the role names are the contract.
AGENT_ROLES: tuple[str, ...] = ("discourse-analyst", "cyborg-anthropologist", "research-assistant")

#: Human-facing names for the same three roles (maintainer update, 2026-11-30). The machine
#: identifiers above stay frozen: they appear in queue names, stored requests and installed skill
#: directories, so changing them would orphan work in flight and break every configured worker.
#: Display names are what a report, a page or a chat turn should say.
AGENT_ROLE_LABELS: dict[str, str] = {
    "discourse-analyst": "Discourse Cartographer",
    "cyborg-anthropologist": "Cyborg Anthropologist",
    "research-assistant": "Cyborg Theorist",
}


def role_label(role: str) -> str:
    """Return the human name for a role, refusing an unknown one rather than echoing it."""
    try:
        return AGENT_ROLE_LABELS[role]
    except KeyError as exc:
        raise AgentContractError(f"unknown agent role: {role!r}") from exc


#: A role may delegate once (to a retrieval or collection role), never in a loop.
MAX_DELEGATION_DEPTH = 1

RESULT_STATUSES = ("ok", "refused", "failed", "expired", "unavailable")


class AgentContractError(ValueError):
    """The request or result violates the contract; refuse it before it reaches a queue."""


class PermissionScope(BaseModel):
    """Which operations a caller may ask a role to perform, and for which project."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    project_id: str
    operations: tuple[str, ...]

    def permits(self, operation: str) -> bool:
        return operation in self.operations

    def validate_operations(self) -> None:
        unknown = [operation for operation in self.operations if operation not in AGENT_OPERATIONS]
        if unknown:
            raise AgentContractError(f"unknown agent operation(s): {sorted(unknown)}")


class AgentRequest(BaseModel):
    """One request for one operation by one role, with its provenance and its limits."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = CONTRACT_VERSION
    project_id: str
    task_id: str
    idempotency_key: str
    correlation_id: str
    parent_task_id: str = ""
    depth: int = 0
    caller: str
    target: str
    operation: str
    payload_ref: str = ""
    deadline_at: datetime
    attempt: int = 1
    config_revision: str = ""
    prompt_revision: str = ""
    model_revision: str = ""
    permissions: PermissionScope

    def validate_request(self) -> "AgentRequest":
        """Every refusal this contract can make, in one place, before anything is queued."""
        if self.contract_version != CONTRACT_VERSION:
            raise AgentContractError(
                f"unsupported contract version {self.contract_version!r}; expected {CONTRACT_VERSION!r}"
            )
        if not self.project_id.strip():
            raise AgentContractError("agent request requires project_id")
        if self.operation not in AGENT_OPERATIONS:
            raise AgentContractError(f"unknown agent operation {self.operation!r}")
        if self.target not in AGENT_ROLES:
            raise AgentContractError(f"unknown agent role {self.target!r}")
        if self.permissions.project_id != self.project_id:
            raise AgentContractError(
                "permissions belong to another project; a role may not be asked across project boundaries"
            )
        if not self.permissions.permits(self.operation):
            raise AgentContractError(
                f"operation {self.operation!r} is outside the caller's permission scope"
            )
        if self.depth > MAX_DELEGATION_DEPTH:
            raise AgentContractError(
                f"delegation depth {self.depth} exceeds the contract limit {MAX_DELEGATION_DEPTH}"
            )
        if self.attempt < 1:
            raise AgentContractError("attempt numbering starts at 1")
        if self.deadline_at.tzinfo is None:
            raise AgentContractError(
                "deadline must be timezone-aware; a naive deadline is not a deadline"
            )
        return self

    def expired(self, now: datetime | None = None) -> bool:
        return (now or datetime.now(UTC)) >= self.deadline_at

    def to_message(self, *, run_id: str) -> MessageEnvelope:
        """Bridge to the existing transport. The body carries the contract, the payload stays durable."""
        self.validate_request()
        body = self.model_dump(mode="json", exclude={"permissions"})
        body["permitted_operations"] = list(self.permissions.operations)
        return MessageEnvelope.build(
            project_id=self.project_id,
            run_id=run_id,
            sender=self.caller,
            recipient=self.target,
            message_type=f"agent-request:{self.operation}",
            config_revision=self.config_revision or "unversioned",
            correlation_id=self.correlation_id,
            task_id=self.task_id,
            payload_ref=self.payload_ref,
            body=body,
        )

    @classmethod
    def from_message(cls, message: MessageEnvelope) -> "AgentRequest":
        body = dict(message.body or {})
        if not body:
            raise AgentContractError("agent request message carries no body")
        body.pop("permitted_operations", None)
        body.setdefault("task_id", message.task_id)
        body.setdefault("correlation_id", message.correlation_id)
        body.setdefault("payload_ref", message.payload_ref)
        body.setdefault("project_id", message.project_id)
        permissions = PermissionScope(
            project_id=message.project_id,
            operations=tuple(
                (message.body or {}).get("permitted_operations") or (body["operation"],)
            ),
        )
        request = cls(**{**body, "permissions": permissions})
        return request.validate_request()

    def delegate(
        self,
        *,
        target: str,
        operation: str,
        permissions: PermissionScope,
        deadline_at: datetime | None = None,
        payload_ref: str = "",
    ) -> "AgentRequest":
        """A bounded hand-off to another role, carrying the lineage instead of starting fresh."""
        child = self.model_copy(
            update={
                "task_id": str(uuid.uuid4()),
                "idempotency_key": f"{self.idempotency_key}:{operation}",
                "parent_task_id": self.task_id,
                "depth": self.depth + 1,
                "caller": self.target,
                "target": target,
                "operation": operation,
                "payload_ref": payload_ref or self.payload_ref,
                "deadline_at": deadline_at or self.deadline_at,
                "attempt": 1,
                "permissions": permissions,
            }
        )
        return child.validate_request()


class AgentResult(BaseModel):
    """What came back. ``result_ref`` points at a durable document, never at a payload in the envelope."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = CONTRACT_VERSION
    project_id: str
    task_id: str
    correlation_id: str
    operation: str
    target: str
    status: Literal["ok", "refused", "failed", "expired", "unavailable"]
    result_ref: str = ""
    error: str = ""
    attempt: int = 1
    model_revision: str = ""
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def validate_result(self) -> "AgentResult":
        if self.status not in RESULT_STATUSES:
            raise AgentContractError(f"unknown result status {self.status!r}")
        if self.status == "ok" and not self.result_ref:
            raise AgentContractError(
                "a successful agent result must reference a durable result document"
            )
        if self.status != "ok" and not self.error:
            raise AgentContractError(f"a {self.status} result must say why")
        return self

    def to_document(self, *, idempotency_key: str) -> dict[str, Any]:
        """The durable form, keyed the same way as the task so a retry overwrites rather than doubles."""
        self.validate_result()
        document = self.model_dump(mode="json")
        document["idempotency_key"] = idempotency_key
        document["contract_version"] = self.contract_version
        return document


def new_request(
    *,
    project_id: str,
    caller: str,
    target: str,
    operation: str,
    permissions: PermissionScope,
    payload_ref: str = "",
    timeout_seconds: float = 300.0,
    correlation_id: str | None = None,
    idempotency_key: str | None = None,
    config_revision: str = "",
    prompt_revision: str = "",
    model_revision: str = "",
    now: datetime | None = None,
) -> AgentRequest:
    """Build a validated request. The task id doubles as the correlation id unless one is supplied."""
    if target not in AGENT_ROLES:
        raise AgentContractError(f"unknown agent role {target!r}")
    task_id = str(uuid.uuid4())
    moment = now or datetime.now(UTC)
    request = AgentRequest(
        project_id=project_id,
        task_id=task_id,
        idempotency_key=idempotency_key or f"{operation}:{task_id}",
        correlation_id=correlation_id or task_id,
        caller=caller,
        target=target,
        operation=operation,
        payload_ref=payload_ref,
        deadline_at=moment + timedelta(seconds=timeout_seconds),
        config_revision=config_revision,
        prompt_revision=prompt_revision,
        model_revision=model_revision,
        permissions=permissions,
    )
    return request.validate_request()


def report_ready_event(
    *, project_id: str, report_id: str, scope: Mapping[str, Any], result_ref: str, produced_by: str
) -> dict[str, Any]:
    """The ``report_ready`` notification body: a reference and its scope, never the report text."""
    if not report_id or not result_ref:
        raise AgentContractError("report_ready requires a report id and a durable result reference")
    return {
        "event": "report_ready",
        "contract_version": CONTRACT_VERSION,
        "project_id": project_id,
        "report_id": report_id,
        "scope": dict(scope),
        "result_ref": result_ref,
        "produced_by": produced_by,
    }


@dataclass(slots=True)
class AgentTask:
    """A durable task row: the request, its state, and the result once there is one."""

    request: AgentRequest
    state: str = "queued"
    result: AgentResult | None = None
    dispatched_at: datetime | None = None
    acknowledged_at: datetime | None = None
    attempts: int = 0


class AgentTaskStore(Protocol):
    """Durable task/result storage. Acknowledge only after the writes below succeed."""

    def enqueue(
        self, request: AgentRequest
    ) -> tuple[AgentTask, bool]:  # pragma: no cover - protocol
        """Return ``(task, created)``; a repeated idempotency key returns the existing task."""

    def claim(self, task_id: str) -> AgentTask | None: ...  # pragma: no cover - protocol

    def complete(
        self, result: AgentResult, *, idempotency_key: str
    ) -> AgentTask:  # pragma: no cover
        ...

    def status(self, *, project_id: str, task_id: str) -> AgentTask | None:  # pragma: no cover
        ...


@dataclass(slots=True)
class InMemoryAgentTaskStore:
    """Reference implementation used by the tests and by the direct/offline mode."""

    tasks: dict[str, AgentTask] = field(default_factory=dict)
    _by_key: dict[str, str] = field(default_factory=dict)

    def enqueue(self, request: AgentRequest) -> tuple[AgentTask, bool]:
        request.validate_request()
        existing = self._by_key.get(request.idempotency_key)
        if existing is not None:
            return self.tasks[existing], False
        task = AgentTask(request=request)
        self.tasks[request.task_id] = task
        self._by_key[request.idempotency_key] = request.task_id
        return task, True

    def claim(self, task_id: str) -> AgentTask | None:
        task = self.tasks.get(task_id)
        if task is None or task.state in {"done", "failed", "refused"}:
            return None
        task.state = "in_flight"
        task.dispatched_at = datetime.now(UTC)
        task.attempts += 1
        return task

    def complete(self, result: AgentResult, *, idempotency_key: str) -> AgentTask:
        result.validate_result()
        task_id = self._by_key.get(idempotency_key)
        if task_id is None:
            raise AgentContractError(f"no task for idempotency key {idempotency_key!r}")
        task = self.tasks[task_id]
        if task.result is not None and task.result.task_id == result.task_id:
            return task  # a retried delivery lands on the same result instead of double-publishing
        task.result = result
        task.state = "done" if result.status == "ok" else result.status
        task.acknowledged_at = datetime.now(UTC)
        return task

    def status(self, *, project_id: str, task_id: str) -> AgentTask | None:
        task = self.tasks.get(task_id)
        if task is None or task.request.project_id != project_id:
            return None
        return task


class MongoAgentTaskStore:
    """Mongo-backed store in the project's own namespace, with the same idempotency rule.

    Collection naming follows the repository convention (``<project>__agent_tasks``); the payload body is
    never stored here — ``payload_ref`` points at the durable document the caller already wrote.
    """

    def __init__(self, collection: Any, *, separator: str = "__") -> None:
        self.collection = collection
        self.separator = separator

    @classmethod
    def for_project(
        cls, database: Any, project_id: str, *, separator: str = "__"
    ) -> "MongoAgentTaskStore":
        return cls(database[f"{project_id}{separator}agent_tasks"], separator=separator)

    def enqueue(self, request: AgentRequest) -> tuple[AgentTask, bool]:
        request.validate_request()
        document = {
            "_id": request.idempotency_key,
            "contract_version": request.contract_version,
            "project_id": request.project_id,
            "task_id": request.task_id,
            "operation": request.operation,
            "target": request.target,
            "caller": request.caller,
            "correlation_id": request.correlation_id,
            "parent_task_id": request.parent_task_id,
            "depth": request.depth,
            "payload_ref": request.payload_ref,
            "deadline_at": request.deadline_at,
            "state": "queued",
            "attempts": 0,
            "request": request.model_dump(mode="json"),
        }
        try:
            self.collection.insert_one(document)
            created = True
        except Exception:  # duplicate key: the same request is already queued or finished
            created = False
        document = self.collection.find_one({"_id": request.idempotency_key}) or document
        return AgentTask(request=request, state=str(document.get("state", "queued"))), created

    def claim(self, task_id: str) -> AgentTask | None:
        updated = self.collection.find_one_and_update(
            {"task_id": task_id, "state": "queued"},
            {
                "$set": {"state": "in_flight", "dispatched_at": datetime.now(UTC)},
                "$inc": {"attempts": 1},
            },
        )
        if updated is None:
            return None
        # Read the row back rather than trusting the driver's return-document mode: the attempt count
        # after the increment is the only one worth reporting.
        document = self.collection.find_one({"task_id": task_id}) or updated
        request = AgentRequest(**document["request"])
        return AgentTask(
            request=request,
            state="in_flight",
            attempts=int(document.get("attempts", 0)),
            dispatched_at=document.get("dispatched_at"),
        )

    def complete(self, result: AgentResult, *, idempotency_key: str) -> AgentTask:
        result.validate_result()
        document = self.collection.find_one_and_update(
            {"_id": idempotency_key},
            {
                "$set": {
                    "state": "done" if result.status == "ok" else result.status,
                    "result": result.to_document(idempotency_key=idempotency_key),
                    "acknowledged_at": datetime.now(UTC),
                }
            },
        )
        if document is None:
            raise AgentContractError(f"no task for idempotency key {idempotency_key!r}")
        request = AgentRequest(**document["request"])
        return AgentTask(request=request, state=str(document.get("state")), result=result)

    def status(self, *, project_id: str, task_id: str) -> AgentTask | None:
        document = self.collection.find_one({"task_id": task_id, "project_id": project_id})
        if document is None:
            return None
        request = AgentRequest(**document["request"])
        raw = dict(document.get("result") or {})
        # The stored form carries the idempotency key so a retry can find it; the model itself must not.
        raw.pop("idempotency_key", None)
        return AgentTask(
            request=request,
            state=str(document.get("state", "queued")),
            result=AgentResult(**raw) if raw else None,
        )


def role_scope(project_id: str, operations: Sequence[str]) -> PermissionScope:
    """A validated scope, so a misconfigured role fails at start-up rather than mid-run."""
    scope = PermissionScope(project_id=project_id, operations=tuple(operations))
    scope.validate_operations()
    return scope
