"""The programme relation: umbrella membership is not a data relation (#313 umbrella directive).

The membership list lives on the umbrella, not as a `parent:` key on each member. That choice is
tested here as well as implemented: a member profile must not contain another study's identifier,
because `test_issue_653_study_registry.py` relies on that to prove a planned study has not borrowed an
active study's method.

Written against temporary registries rather than the shipped one, so a future edit to a project YAML
cannot silently change what these tests assert. The shipped registry is checked by one separate test at
the bottom, which asserts only the relation, not the values of any other key.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from laclaugpt_data_analysis.project_registry import (  # noqa: E402
    ProjectConfigError,
    list_projects,
    load_project,
    programme_members,
    programme_root,
)

MINIMAL = """project: {pid}
version: 1
status: {status}
family_id: fam
scope: test
dataset:
  title: {pid}
  languages: [en]
analysis:
  laclau: true
"""


def make_registry(tmp_path: Path, studies: dict[str, str]) -> Path:
    """Write one YAML per study; the value is the extra keys block."""
    directory = tmp_path / "projects"
    directory.mkdir()
    for pid, extra in studies.items():
        text = MINIMAL.format(pid=pid, status="active") + extra
        (directory / f"{pid}.yaml").write_text(text, encoding="utf-8")
    return directory


def test_study_not_listed_by_any_umbrella_is_its_own_root(tmp_path: Path) -> None:
    directory = make_registry(tmp_path, {"solo": ""})
    assert programme_root("solo", projects_dir=directory) == "solo"
    assert load_project("solo", projects_dir=directory).programme_members == []


def test_member_resolves_to_the_umbrella(tmp_path: Path) -> None:
    directory = make_registry(
        tmp_path,
        {"umbrella": "programme_members: [member]\n", "member": ""},
    )
    assert programme_root("member", projects_dir=directory) == "umbrella"
    members = [profile.id for profile in programme_members("umbrella", projects_dir=directory)]
    assert members == ["member", "umbrella"]


def test_membership_is_transitive_through_a_sub_programme(tmp_path: Path) -> None:
    directory = make_registry(
        tmp_path,
        {
            "top": "programme_members: [middle]\n",
            "middle": "programme_members: [leaf]\n",
            "leaf": "",
        },
    )
    assert programme_root("leaf", projects_dir=directory) == "top"
    assert [p.id for p in programme_members("top", projects_dir=directory)] == [
        "leaf",
        "middle",
        "top",
    ]


def test_member_that_does_not_exist_is_refused(tmp_path: Path) -> None:
    directory = make_registry(tmp_path, {"umbrella": "programme_members: [ghost]\n"})
    with pytest.raises(ProjectConfigError, match="unknown project"):
        programme_members("umbrella", projects_dir=directory)


def test_two_umbrellas_claiming_one_study_is_refused(tmp_path: Path) -> None:
    directory = make_registry(
        tmp_path,
        {
            "first": "programme_members: [shared]\n",
            "second": "programme_members: [shared]\n",
            "shared": "",
        },
    )
    with pytest.raises(ProjectConfigError, match="more than one umbrella"):
        programme_root("shared", projects_dir=directory)


def test_cycle_is_refused_and_named(tmp_path: Path) -> None:
    directory = make_registry(
        tmp_path,
        {"a": "programme_members: [b]\n", "b": "programme_members: [a]\n"},
    )
    with pytest.raises(ProjectConfigError, match="programme cycle"):
        programme_root("a", projects_dir=directory)


def test_self_membership_is_refused(tmp_path: Path) -> None:
    directory = make_registry(tmp_path, {"selfish": "programme_members: [selfish]\n"})
    with pytest.raises(ProjectConfigError, match="its own member"):
        programme_root("selfish", projects_dir=directory)


def test_data_boundary_defaults_to_separate(tmp_path: Path) -> None:
    """The safe default: a missing declaration must never read as permission to pool."""
    directory = make_registry(tmp_path, {"quiet": ""})
    assert load_project("quiet", projects_dir=directory).data_boundary == "separate"


def test_data_boundary_must_be_declared_to_pool(tmp_path: Path) -> None:
    directory = make_registry(tmp_path, {"pooled": "data_boundary: shared\n"})
    assert load_project("pooled", projects_dir=directory).data_boundary == "shared"


def test_shipped_registry_declares_the_umbrella_without_pooling() -> None:
    """The declaration of record: one umbrella, two members, no pooling, no activation by membership."""
    assert programme_root("ai26") == "ai26"
    members = {profile.id: profile for profile in programme_members("ai26")}
    assert set(members) == {"ai26", "ep24", "fi27"}
    assert members["ai26"].programme_members == ["ep24", "fi27"]
    for member in ("ep24", "fi27"):
        assert members[member].data_boundary == "separate"
        # A member profile does not name the umbrella: membership is declared once, on the umbrella.
        assert "ai26" not in members[member].path.read_text(encoding="utf-8")
    # EP24 stays unschedulable: umbrella membership is not an activation.
    assert members["ep24"].status != "active"
    # And the registry still lists exactly three studies.
    assert [p.id for p in list_projects()] == ["ai26", "ep24", "fi27"]
