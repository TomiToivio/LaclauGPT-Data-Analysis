"""The project registry must be plural, explicit and fail-closed (#140).

LaclauGPT is a generic pipeline that runs several projects at once. The registry is the one place
that decides which projects exist, and it must never guess: an unknown id, a duplicate id or a
profile that disagrees with its own filename is an error, not something to analyse anyway.

The tests below use synthetic profiles for the plural cases, and the repository's real AI26 profile
for the compatibility case — adding FI27 later must not change how AI26 loads.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from laclaugpt_data_analysis.project_registry import (
    PROJECTS_DIR,
    ProjectConfigError,
    active_projects,
    list_projects,
    load_project,
    project_ids,
)


def write_project(directory: Path, filename: str, body: str) -> Path:
    path = directory / filename
    path.write_text(textwrap.dedent(body).strip() + "\n", encoding="utf-8")
    return path


MINIMAL = """
    project: {pid}
    title: {title}
    dataset:
      languages: [fi]
    analysis:
      laclau: true
"""


def test_the_repository_registers_ai26_without_changing_it():
    """The live project loads from its existing file, including the keys the pipeline already uses."""
    profile = load_project("ai26")

    assert profile.id == "ai26"
    assert profile.active is True
    assert profile.title.startswith("Ideological contestation over AI")
    assert "en" in profile.languages and "fi" in profile.languages
    assert profile.raw["analysis"]["laclau"] is True
    assert profile.path == PROJECTS_DIR / "ai26.yaml"


def test_several_projects_can_be_active_at_the_same_time(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="alpha", title="Alpha study"))
    write_project(tmp_path, "beta.yaml", MINIMAL.format(pid="beta", title="Beta study"))

    profiles = list_projects(projects_dir=tmp_path)

    assert [p.id for p in profiles] == ["alpha", "beta"]
    assert [p.id for p in active_projects(projects_dir=tmp_path)] == ["alpha", "beta"]


def test_an_inactive_project_is_declared_but_not_run(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="alpha", title="Alpha"))
    write_project(
        tmp_path,
        "gamma.yaml",
        MINIMAL.format(pid="gamma", title="Gamma") + "\n    active: false",
    )

    assert project_ids(projects_dir=tmp_path) == ["alpha", "gamma"]
    assert [p.id for p in active_projects(projects_dir=tmp_path)] == ["alpha"]


def test_an_unknown_project_id_names_the_known_ones(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="alpha", title="Alpha"))

    with pytest.raises(ProjectConfigError) as excinfo:
        load_project("fi27", projects_dir=tmp_path)

    message = str(excinfo.value)
    assert "unknown project 'fi27'" in message
    assert "alpha" in message


def test_a_profile_that_disagrees_with_its_filename_is_refused(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="beta", title="Mislabelled"))

    with pytest.raises(ProjectConfigError, match="declares project 'beta', expected 'alpha'"):
        load_project("alpha", projects_dir=tmp_path)


def test_a_profile_missing_a_required_key_is_refused(tmp_path: Path):
    write_project(
        tmp_path,
        "alpha.yaml",
        """
        project: alpha
        title: Alpha
        dataset:
          languages: [fi]
        """,
    )

    with pytest.raises(ProjectConfigError, match="missing required key"):
        load_project("alpha", projects_dir=tmp_path)


def test_two_files_with_the_same_project_id_are_refused(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="alpha", title="Alpha"))
    write_project(tmp_path, "alpha_copy.yaml", MINIMAL.format(pid="alpha", title="Alpha again"))

    with pytest.raises(ProjectConfigError, match="duplicate project id 'alpha'"):
        list_projects(projects_dir=tmp_path)


def test_a_non_project_yaml_in_the_directory_is_refused(tmp_path: Path):
    (tmp_path / "notes.yaml").write_text("note: this is not a project\n", encoding="utf-8")

    with pytest.raises(ProjectConfigError, match="is not a project profile"):
        list_projects(projects_dir=tmp_path)


def test_a_malformed_yaml_is_refused_rather_than_skipped(tmp_path: Path):
    (tmp_path / "broken.yaml").write_text("project: [unclosed\n", encoding="utf-8")

    with pytest.raises(ProjectConfigError, match="unreadable or malformed"):
        list_projects(projects_dir=tmp_path)


def test_the_question_pack_is_optional_and_never_invented(tmp_path: Path):
    write_project(tmp_path, "alpha.yaml", MINIMAL.format(pid="alpha", title="Alpha"))
    write_project(
        tmp_path,
        "beta.yaml",
        MINIMAL.format(pid="beta", title="Beta")
        + "\n    questions:\n      pack: projects/beta/questions_v1",
    )

    assert load_project("alpha", projects_dir=tmp_path).questions is None
    assert load_project("beta", projects_dir=tmp_path).questions == "projects/beta/questions_v1"
