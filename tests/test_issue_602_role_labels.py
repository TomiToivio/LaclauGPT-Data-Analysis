"""The role rename must not move the machine identifiers (#602).

The maintainer renamed the three roles on 2026-11-30 (Discourse Cartographer, Cyborg
Anthropologist, Cyborg Theorist) and asked that compatible existing machine identifiers be preserved.
Two different things are being named here and they must not be confused:

* the **machine identifier** — `discourse-analyst`, `cyborg-anthropologist`, `research-assistant`.
  It is written into Redis stream names, durable request documents and the installed skill
  directories. Renaming one orphans work in flight and breaks every configured worker.
* the **display name** — what a report, a dashboard page or a chat turn says.

These tests pin the split: the identifiers are frozen exactly, every identifier has a display name,
and an unknown role is refused rather than echoed back into a page.
"""

from __future__ import annotations

import pytest

from laclaugpt_data_analysis.agents.contract import (
    AGENT_ROLE_LABELS,
    AGENT_ROLES,
    AgentContractError,
    role_label,
)


def test_the_machine_identifiers_are_frozen():
    """A change here is a migration, not a rename; it must break this test first."""
    assert AGENT_ROLES == (
        "discourse-analyst",
        "cyborg-anthropologist",
        "research-assistant",
    )


def test_every_role_has_a_display_name():
    assert set(AGENT_ROLE_LABELS) == set(AGENT_ROLES)
    assert all(label.strip() for label in AGENT_ROLE_LABELS.values())


def test_the_canonical_display_names_are_the_maintainer_ones():
    assert AGENT_ROLE_LABELS["discourse-analyst"] == "Discourse Cartographer"
    assert AGENT_ROLE_LABELS["cyborg-anthropologist"] == "Cyborg Anthropologist"
    assert AGENT_ROLE_LABELS["research-assistant"] == "Cyborg Theorist"


@pytest.mark.parametrize("role", AGENT_ROLES)
def test_role_label_returns_the_label_for_a_real_identifier(role):
    assert role_label(role) == AGENT_ROLE_LABELS[role]


@pytest.mark.parametrize("role", ["", "discourse-cartographer", "Discourse Cartographer", "ep24"])
def test_an_unknown_role_is_refused_rather_than_echoed(role):
    """A display name is not an identifier: passing one must not silently succeed."""
    with pytest.raises(AgentContractError):
        role_label(role)
