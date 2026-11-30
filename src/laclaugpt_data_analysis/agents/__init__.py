"""Optional agent-role contract for AI26 (issue #602).

Importing this package must never require a transport, a provider or network access: the contract is
plain Pydantic models plus a store protocol, and the transports are the repository's existing ones
(``coordination.MessageBus``, ``task_queue``). Nothing in the baseline Analysis pipeline imports it.
"""

from .contract import (
    AGENT_OPERATIONS,
    AGENT_ROLES,
    CONTRACT_VERSION,
    MAX_DELEGATION_DEPTH,
    AgentContractError,
    AgentRequest,
    AgentResult,
    AgentTask,
    AgentTaskStore,
    InMemoryAgentTaskStore,
    MongoAgentTaskStore,
    PermissionScope,
    new_request,
    report_ready_event,
    role_scope,
)

__all__ = [
    "AGENT_OPERATIONS",
    "AGENT_ROLES",
    "CONTRACT_VERSION",
    "MAX_DELEGATION_DEPTH",
    "AgentContractError",
    "AgentRequest",
    "AgentResult",
    "AgentTask",
    "AgentTaskStore",
    "InMemoryAgentTaskStore",
    "MongoAgentTaskStore",
    "PermissionScope",
    "new_request",
    "report_ready_event",
    "role_scope",
]
