"""Role identifiers and their display names (issue #602).

The maintainer renamed the three research roles on 2026-11-30 — Discourse Cartographer, Cyborg
Anthropologist, Cyborg Theorist — and asked that the existing machine identifiers be preserved, because they
are written into Redis stream names, durable request documents and installed skill directories.

Two things are being named here and they must not be confused:

* the **machine identifier** (`discourse-analyst`, `cyborg-anthropologist`, `research-assistant`) — frozen;
  changing one is a migration, not a rename;
* the **display name** — what a report, a dashboard page or a chat turn says.

This module lives beside the contract rather than inside it: the contract is one implementation with one
dispatcher, and display names are not a second contract, only data about the roles that contract names.
"""

from __future__ import annotations

AGENT_ROLES: tuple[str, ...] = (
    "discourse-analyst",
    "cyborg-anthropologist",
    "research-assistant",
)

AGENT_ROLE_LABELS: dict[str, str] = {
    "discourse-analyst": "Discourse Cartographer",
    "cyborg-anthropologist": "Cyborg Anthropologist",
    "research-assistant": "Cyborg Theorist",
}


class AgentRoleError(ValueError):
    """An unknown role was used where an identifier is required."""


def role_label(role: str) -> str:
    """Return the human name for a role, refusing an unknown one rather than echoing it.

    Echoing an unknown string into a page is how a display name quietly becomes an identifier: callers pass
    ``"Discourse Cartographer"`` once, it renders, and then someone wires a stream to it.
    """
    try:
        return AGENT_ROLE_LABELS[role]
    except KeyError as exc:
        raise AgentRoleError(f"unknown agent role: {role!r}") from exc


def is_known_role(role: str) -> bool:
    """Check whether a string maps to one of the defined agent role labels."""
    return role in AGENT_ROLE_LABELS
