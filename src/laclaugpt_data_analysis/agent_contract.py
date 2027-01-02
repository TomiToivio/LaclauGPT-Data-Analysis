"""Optional AI26 Hermes transport contract, independent of network clients.

Redis carries identifiers only. The authenticated service resolves payloads
and scopes in durable storage; an envelope is not an authorization grant.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

VERSION = "ai26-agents-v1"
PREFIX = "laclaugpt:ai26:agents:v1"
HEARTBEAT_SECONDS = 15
HEARTBEAT_TTL = 60
RETRY_DELAY = timedelta(hours=1)

#: Claim priority advertised by a worker. Higher wins. Convention: Laskin (always-on
#: server) 100, NooPunk (interactive workstation) 50, research laptop 0. A laptop is
#: therefore a last resort, and because its heartbeat expires after HEARTBEAT_TTL it
#: cannot claim at all while it is offline.
DEFAULT_CLAIM_PRIORITY = 0


#: The three frozen machine identifiers. They appear in Redis stream names, stored request documents and
#: installed skill directories: renaming one orphans work in flight and breaks every configured worker.
AGENT_ROLES: tuple[str, ...] = ("discourse-analyst", "cyborg-anthropologist", "research-assistant")

#: Human-facing names for the same three roles (maintainer update, 2026-11-30). A display name is not an
#: identifier; passing one to :func:`role_label` is refused rather than echoed.
AGENT_ROLE_LABELS: dict[str, str] = {
    "discourse-analyst": "Discourse Cartographer",
    "cyborg-anthropologist": "Cyborg Anthropologist",
    "research-assistant": "Cyborg Theorist",
}


class AgentContractError(ValueError):
    """A value that does not satisfy the shared AI26 agent contract."""


def role_label(role: str) -> str:
    """Return the human name for a role, refusing an unknown one rather than echoing it."""
    try:
        return AGENT_ROLE_LABELS[role]
    except KeyError as exc:
        raise AgentContractError(f"unknown agent role: {role!r}") from exc


class Operation(StrEnum):
    """Task operation codes for the agent transport contract."""
    RETRIEVE = "rag.retrieve"
    ANSWER = "research.answer"
    DISCOVER = "collection.discover"
    SUBMIT_URLS = "collection.submit_urls"
    FIELD_REPORT = "collection.field_report"
    SUMMARIZE = "analysis.summarize"
    TRENDS = "analysis.trends"
    REPORT_STATUS = "analysis.report_status"


class Contract(BaseModel):
    """Frozen base model for all agent transport contract documents."""
    model_config = ConfigDict(extra="forbid", frozen=True)


class Request(Contract):
    """Agent task request with idempotent deduplication, priority and ttl."""
    contract_version: Literal["ai26-agents-v1"] = VERSION
    project_id: Literal["ai26"] = "ai26"
    task_id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    correlation_id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    parent_task_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    caller: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    operation: Operation
    payload_ref: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    idempotency_key: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    permission_scope: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    deadline: AwareDatetime
    depth: int = Field(default=0, ge=0, le=1)
    attempt: int = Field(default=1, ge=1, le=5)
    config_revision: str
    prompt_revision: str
    model_revision: str
    required_capabilities: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def delegation_depth(self) -> Request:
        """Validate that parent_task_id and depth agree, preventing self-delegation."""
        if bool(self.parent_task_id) != bool(self.depth):
            raise ValueError("parent and delegation depth must agree")
        if self.parent_task_id == self.task_id:
            raise ValueError("self delegation is forbidden")
        return self

    def delegate(
        self,
        *,
        task_id: str,
        caller: str,
        operation: Operation,
        payload_ref: str,
        idempotency_key: str,
        required_capabilities: frozenset[str] = frozenset(),
    ) -> Request:
        """Build a single-hop follow-up within the parent's scope and deadline."""
        if self.parent_task_id is not None:
            raise ValueError("delegation depth exhausted")
        return Request.model_validate(
            {
                **self.model_dump(),
                "task_id": task_id,
                "parent_task_id": self.task_id,
                "depth": 1,
                "caller": caller,
                "operation": operation,
                "payload_ref": payload_ref,
                "idempotency_key": idempotency_key,
                "attempt": 1,
                "required_capabilities": required_capabilities | self.required_capabilities,
            }
        )


class Worker(Contract):
    """Worker registration heartbeat with instance identity, priority and claim capacity."""
    contract_version: Literal["ai26-agents-v1"] = VERSION
    project_id: Literal["ai26"] = "ai26"
    instance_id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    boot_id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    heartbeat: AwareDatetime
    state: Literal["idle", "busy", "draining"]
    operations: frozenset[Operation]
    scopes: frozenset[str]
    capabilities: frozenset[str] = frozenset()
    skill_revision: str
    model_revision: str
    capacity: int = Field(default=1, ge=1, le=32)
    in_flight: int = Field(default=0, ge=0, le=32)
    #: Higher-priority machines claim first. Laptop workers stay at 0 so a slow or
    #: frequently-offline WSL box never takes work a server could have processed.
    claim_priority: int = Field(default=DEFAULT_CLAIM_PRIORITY, ge=0, le=100)

    @model_validator(mode="after")
    def valid_capacity(self) -> Worker:
        """Ensure in-flight work does not exceed declared capacity."""
        if self.in_flight > self.capacity:
            raise ValueError("in-flight work exceeds capacity")
        return self


class Decision(Contract):
    """Agent dispatch decision: available/busy/offline/expired with optional worker assignment."""
    status: Literal["available", "busy", "offline", "expired"]
    worker_id: str | None = None


def choose_worker(request: Request, workers: list[Worker], now: datetime) -> Decision:
    """Select a compatible live candidate; caller must atomically reserve it."""
    if now >= request.deadline:
        return Decision(status="expired")
    live = [
        w
        for w in workers
        if timedelta(0) <= now - w.heartbeat < timedelta(seconds=HEARTBEAT_TTL)
        and request.operation in w.operations
        and request.permission_scope in w.scopes
        and request.required_capabilities <= w.capabilities
    ]
    if not live:
        return Decision(status="offline")
    free = [w for w in live if w.state != "draining" and w.in_flight < w.capacity]
    if not free:
        return Decision(status="busy")
    # Claim priority first: always-on servers and workstations take work before the
    # laptop, whose heartbeat is the only proof that it is online at all. Within one
    # priority tier, balance by utilisation; a stable per-task tie breaker avoids all
    # dispatchers preferring one machine.
    selected = min(
        free,
        key=lambda w: (
            -w.claim_priority,
            w.in_flight / w.capacity,
            hashlib.sha256(f"{request.task_id}:{w.instance_id}".encode()).hexdigest(),
        ),
    )
    return Decision(status="available", worker_id=selected.instance_id)


def fallback(operation: Operation, *, scheduled: bool = False) -> str:
    """Return a human-readable fallback label for operations that cannot be dispatched right now."""
    if operation == Operation.RETRIEVE:
        return "direct_rag"
    if scheduled or operation in {Operation.DISCOVER, Operation.SUBMIT_URLS}:
        return "defer_one_hour"
    return "unavailable"


def utcnow() -> datetime:
    """Return the current UTC timestamp as an aware datetime."""
    return datetime.now(UTC)
