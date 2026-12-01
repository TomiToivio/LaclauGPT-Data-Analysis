"""A study registry that says what may run, and what may only be read (#653).

The registry exists so a pipeline can hold several research projects without any stage learning their
names. That only works if the registry is honest about *lifecycle*: AI26 is running, FI27 is an
intention, EP24 is a reproducibility case. The dangerous failure is not a crash — it is a plausible
analysis produced for a corpus nobody authorised, because a planned study looked schedulable.

These tests pin the three states, the validation that keeps them unambiguous, and the one rule that
matters at 3 a.m.: only `active` studies are schedulable.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from laclaugpt_data_analysis.project_registry import (
    PROJECTS_DIR,
    STUDY_STATUSES,
    ProjectConfigError,
    active_projects,
    list_projects,
    load_project,
    project_ids,
    schedulable,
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


def study(pid: str, **top_level: str) -> str:
    """A minimal profile plus top-level keys, the way a real profile would declare them."""
    body = textwrap.dedent(MINIMAL.format(pid=pid, title=pid.title())).strip()
    extra = "".join(f"\n{key}: {value}" for key, value in top_level.items())
    return body + extra


# ------------------------------------------------------------------ the repository's own three studies


def test_the_registry_holds_exactly_the_three_known_studies() -> None:
    assert project_ids() == ["ai26", "ep24", "fi27"]


@pytest.mark.parametrize(
    ("study_id", "expected"),
    [("ai26", "active"), ("fi27", "planned"), ("ep24", "historical")],
)
def test_each_study_declares_its_lifecycle(study_id: str, expected: str) -> None:
    profile = load_project(study_id)

    assert profile.status == expected
    assert profile.status in STUDY_STATUSES
    assert profile.active is (expected == "active")


def test_only_the_active_study_is_returned_for_analysis() -> None:
    """The scheduler's question is `active_projects()`; the answer must not include intentions."""
    assert [profile.id for profile in active_projects()] == ["ai26"]


@pytest.mark.parametrize("study_id", ["fi27", "ep24"])
def test_a_non_active_study_cannot_be_scheduled(study_id: str) -> None:
    """The refusal names the state, so the caller learns *why* rather than only that it failed."""
    profile = load_project(study_id)

    with pytest.raises(ProjectConfigError, match=f"is {profile.status!r}, not 'active'"):
        schedulable(study_id)


def test_the_active_study_still_loads_exactly_as_before() -> None:
    """#653 is additive: AI26's meaning, title, languages and capabilities are untouched."""
    profile = load_project("ai26")

    assert profile.id == "ai26"
    assert profile.version == 1
    assert profile.family_id == "ai_longitudinal"
    assert profile.title.startswith("Ideological contestation over AI")
    assert {"en", "fi"} <= set(profile.languages)
    assert profile.raw["analysis"]["laclau"] is True
    assert profile.path == PROJECTS_DIR / "ai26.yaml"


def test_the_planned_study_carries_no_borrowed_ai26_method() -> None:
    """FI27 is an intention: it may not silently inherit AI26's codebook or phase-2 capabilities."""
    raw = str(load_project("fi27").raw).casefold()

    assert "ai26" not in raw
    assert "sna" not in raw and "valueflows" not in raw


def test_a_historical_study_is_a_descriptor_not_a_route_to_restricted_data() -> None:
    profile = load_project("ep24")

    assert profile.status == "historical"
    assert "restricted" in str(profile.raw["dataset"].get("note", "")).casefold()


# ------------------------------------------------------------------------------------ the validation


def test_an_unknown_status_is_refused_and_names_the_value(tmp_path: Path) -> None:
    write_project(
        tmp_path,
        "alpha.yaml",
        study("alpha", status="pending"),
    )

    with pytest.raises(ProjectConfigError, match="unknown status 'pending'"):
        load_project("alpha", projects_dir=tmp_path)


def test_a_profile_may_not_disagree_with_itself_about_lifecycle(tmp_path: Path) -> None:
    """`status: planned` with `active: true` would be scheduled by one reader and skipped by another."""
    write_project(
        tmp_path,
        "alpha.yaml",
        study("alpha", status="planned", active="true"),
    )

    with pytest.raises(ProjectConfigError, match="disagrees with itself"):
        load_project("alpha", projects_dir=tmp_path)


def test_a_legacy_profile_without_a_status_derives_one_and_stays_readable(tmp_path: Path) -> None:
    """Profiles written before #653 keep working: `active: false` means planned, not silently active."""
    write_project(tmp_path, "alpha.yaml", study("alpha"))
    write_project(tmp_path, "beta.yaml", study("beta", active="false"))

    assert [p.status for p in list_projects(projects_dir=tmp_path)] == ["active", "planned"]
    assert [p.id for p in active_projects(projects_dir=tmp_path)] == ["alpha"]


def test_an_empty_status_is_refused_rather_than_defaulted(tmp_path: Path) -> None:
    """`status:` with no value is a mistake. Only a *missing* key falls back to the legacy default."""
    write_project(tmp_path, "alpha.yaml", study("alpha", status="null"))

    with pytest.raises(ProjectConfigError, match="declares an empty 'status'"):
        load_project("alpha", projects_dir=tmp_path)


@pytest.mark.parametrize("bad_version", ["0", "-1", "two", "true"])
def test_a_study_version_must_be_a_positive_integer(tmp_path: Path, bad_version: str) -> None:
    write_project(
        tmp_path,
        "alpha.yaml",
        study("alpha", version=bad_version),
    )

    with pytest.raises(ProjectConfigError, match="invalid version"):
        load_project("alpha", projects_dir=tmp_path)


def test_version_pointers_are_exposed_and_must_name_something(tmp_path: Path) -> None:
    write_project(
        tmp_path,
        "alpha.yaml",
        study(
            "alpha", version="2", status="active", codebook_version="v3", question_set_version="'2'"
        ),
    )

    profile = load_project("alpha", projects_dir=tmp_path)

    assert profile.version == 2
    assert profile.policy_versions == {"codebook_version": "v3", "question_set_version": "2"}

    write_project(
        tmp_path,
        "beta.yaml",
        study("beta", status="active", codebook_version="'  '"),
    )
    with pytest.raises(ProjectConfigError, match="invalid codebook_version"):
        load_project("beta", projects_dir=tmp_path)


@pytest.mark.parametrize("flag", ["null", "'false'", "1"])
def test_legacy_active_must_be_boolean(tmp_path: Path, flag: str) -> None:
    write_project(tmp_path, "alpha.yaml", study("alpha", active=flag))
    with pytest.raises(ProjectConfigError, match="active must be a boolean"):
        load_project("alpha", projects_dir=tmp_path)


def test_legacy_version_normalizes_to_integer(tmp_path: Path) -> None:
    write_project(tmp_path, "alpha.yaml", study("alpha", version="v1"))
    assert load_project("alpha", projects_dir=tmp_path).version == 1
