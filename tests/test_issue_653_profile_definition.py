"""A registry profile must be able to become the versioned definition a verdict cites (#653).

`project_registry` knows *what* a study is; `study_membership.StudyDefinition` is what a verdict points
at. Until they meet, a verdict can only be produced from a definition typed by hand in a test, and the
registry's profiles are decorative.

These tests pin the bridge — and, just as importantly, pin its one refusal: the relevance policy
version is never defaulted. A study that retains everything still has a relevance policy, and a verdict
attached to "v1" that nobody chose looks complete while being impossible to re-check.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from laclaugpt_data_analysis.project_registry import (
    ProjectConfigError,
    load_project,
    project_ids,
)

REPOSITORY_STUDIES = ("ai26", "ep24", "fi27")


def write_project(directory: Path, body: str) -> Path:
    path = directory / "alpha.yaml"
    path.write_text(textwrap.dedent(body).strip() + "\n", encoding="utf-8")
    return path


MINIMAL = """
    project: alpha
    title: Alpha study
    status: active
    dataset:
      languages: [fi]
    analysis:
      laclau: true
"""


def test_the_definition_carries_the_registry_facts(tmp_path: Path) -> None:
    write_project(
        tmp_path,
        MINIMAL
        + "    family_id: elections\n"
        + "    scope: campaign discourse\n"
        + "    relevance_policy_version: rel-v2\n"
        + "    question_set_version: q-v1\n"
        + "    codebook_version: cb-v4\n"
        + "    context_policy_version: ctx-v1\n",
    )

    definition = load_project("alpha", projects_dir=tmp_path).as_study_definition()

    assert definition.study_id == "alpha"
    assert definition.status == "active"
    assert definition.family_id == "elections"
    assert definition.scope == "campaign discourse"
    assert definition.relevance_policy_version == "rel-v2"
    assert definition.question_set_version == "q-v1"
    assert definition.codebook_version == "cb-v4"
    assert definition.context_policy_version == "ctx-v1"
    assert definition.schedulable is True


def test_a_profile_that_declares_no_policy_version_refuses_to_guess_one(tmp_path: Path) -> None:
    """The failure names the field and the file, because the fix is one line in the profile."""
    write_project(tmp_path, MINIMAL)

    with pytest.raises(ProjectConfigError, match="relevance policy version"):
        load_project("alpha", projects_dir=tmp_path).as_study_definition()


def test_the_caller_may_supply_the_policy_version_instead(tmp_path: Path) -> None:
    """A caller that knows which policy it ran under does not have to edit the registry to say so."""
    write_project(tmp_path, MINIMAL)

    definition = load_project("alpha", projects_dir=tmp_path).as_study_definition(
        relevance_policy_version="rel-v9"
    )

    assert definition.relevance_policy_version == "rel-v9"


def test_an_agreeing_argument_is_accepted(tmp_path: Path) -> None:
    write_project(tmp_path, MINIMAL + "    relevance_policy_version: rel-v2\n")

    definition = load_project("alpha", projects_dir=tmp_path).as_study_definition(
        relevance_policy_version="rel-v2"
    )

    assert definition.relevance_policy_version == "rel-v2"


def test_two_different_policy_versions_are_a_contradiction_not_a_preference(tmp_path: Path) -> None:
    """Silently preferring one would attach the verdict to a policy the other side does not name."""
    write_project(tmp_path, MINIMAL + "    relevance_policy_version: rel-v2\n")

    with pytest.raises(ProjectConfigError, match="disagrees about its relevance policy version"):
        load_project("alpha", projects_dir=tmp_path).as_study_definition(
            relevance_policy_version="rel-v9"
        )


@pytest.mark.parametrize("study_id", ["fi27", "ep24"])
def test_a_non_active_study_still_produces_a_definition_but_cannot_be_scheduled(
    study_id: str,
) -> None:
    """Planned and historical studies are readable objects; scheduling them is what is refused."""
    definition = load_project(study_id).as_study_definition(relevance_policy_version="rel-v1")

    assert definition.study_id == study_id
    assert definition.schedulable is False


def test_policy_versions_lists_only_what_the_profile_declares() -> None:
    """No profile currently pins a policy version; the accessor must not invent empty ones."""
    assert load_project("ai26").policy_versions == {}


def test_every_repository_study_declares_a_family_and_a_scope() -> None:
    """The registry is meant to be readable: a study with no family and no scope is a bare id."""
    for study_id in project_ids():
        profile = load_project(study_id)
        assert profile.family_id, f"{study_id} declares no family_id"
        assert profile.scope, f"{study_id} declares no scope"
