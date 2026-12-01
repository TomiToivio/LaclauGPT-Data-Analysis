"""One pipeline, several concurrent research projects (#140).

LaclauGPT is a generic discourse-analysis instrument. A *project* is a profile that says what to
study — its window, languages, relevance rules, contexts, codebook and questions — while the stages
that do the analysis stay shared. This module is the registry that makes that plural: it loads
project profiles, refuses a malformed one by name, and never lets the pipeline guess which project
a record belongs to.

Two rules are worth stating where they can be read:

* **A project profile is configuration, never code.** Adding FI27 or a later AI27 must not add a
  branch to a stage; if it does, the generic claim is false.
* **Unknown and malformed fail closed.** A typo in a project id must raise, not silently analyse a
  corpus with another project's rubric.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import re

import yaml

#: Where project profiles live in this repository.
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "config" / "projects"

#: A profile must declare at least these keys. Everything else is project-specific.
REQUIRED_KEYS = ("project", "dataset", "analysis")


class ProjectConfigError(ValueError):
    """A project profile is missing, malformed, or ambiguous."""


@dataclass(frozen=True)
class ProjectProfile:
    """One study's configuration, as the pipeline sees it."""

    id: str
    title: str
    path: Path
    active: bool
    raw: dict[str, Any] = field(repr=False)

    @property
    def status(self) -> str:
        return self.raw.get("status", "active" if self.active else "planned")

    @property
    def version(self) -> str:
        return self.raw.get("version", "v1")

    #: Convenience accessors. They never invent a value: an absent key is None.
    @property
    def window(self) -> dict[str, Any] | None:
        value = self.raw.get("dataset", {}).get("window")
        return dict(value) if isinstance(value, dict) else None

    @property
    def languages(self) -> list[str]:
        value = self.raw.get("dataset", {}).get("languages") or []
        return [str(item) for item in value]

    @property
    def contexts(self) -> dict[str, str]:
        value = self.raw.get("contexts") or {}
        return {str(k): str(v) for k, v in value.items()}

    @property
    def codebook(self) -> dict[str, Any]:
        value = self.raw.get("codebook") or {}
        return dict(value) if isinstance(value, dict) else {}

    @property
    def questions(self) -> str | None:
        """The project's additive question pack, if it has one."""
        value = (self.raw.get("questions") or {}).get("pack")
        return str(value) if value else None


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ProjectConfigError(f"project profile is unreadable or malformed: {path}") from exc
    if not isinstance(payload, dict):
        raise ProjectConfigError(f"project profile must be a mapping: {path}")
    return payload


def load_project(project_id: str, *, projects_dir: Path | None = None) -> ProjectProfile:
    """Load one project profile by id, failing closed with a named error."""
    if not isinstance(project_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", project_id):
        raise ProjectConfigError("invalid project id")
    directory = Path(projects_dir) if projects_dir is not None else PROJECTS_DIR
    path = directory / f"{project_id}.yaml"
    if not path.is_file():
        known = ", ".join(sorted(p.id for p in list_projects(projects_dir=directory))) or "none"
        raise ProjectConfigError(f"unknown project {project_id!r}; known projects: {known}")

    raw = _read_yaml(path)
    declared = str(raw.get("project") or "").strip()
    if not declared:
        raise ProjectConfigError(f"project profile does not declare 'project': {path}")
    if declared != project_id:
        raise ProjectConfigError(
            f"project profile {path.name} declares project {declared!r}, expected {project_id!r}"
        )
    missing = [key for key in REQUIRED_KEYS if raw.get(key) is None]
    if missing:
        raise ProjectConfigError(
            f"project profile {project_id!r} is missing required key(s): {', '.join(missing)}"
        )

    for key in ("dataset", "analysis"):
        if not isinstance(raw[key], dict):
            raise ProjectConfigError(f"{key} must be a mapping")
    active = raw.get("active", True)
    if type(active) is not bool:
        raise ProjectConfigError("active must be a boolean")
    status = raw.get("status", "active" if active else "planned")
    if status not in ("active", "planned", "historical") or active != (status == "active"):
        raise ProjectConfigError("project status and active flag disagree")
    version = raw.get("version", "v1")
    if not isinstance(version, str) or not version.strip():
        raise ProjectConfigError("project version must be a nonempty string")

    title = str(raw.get("title") or (raw.get("dataset") or {}).get("title") or project_id)
    return ProjectProfile(
        id=project_id,
        title=title,
        path=path,
        active=active,
        raw=raw,
    )


def list_projects(*, projects_dir: Path | None = None) -> list[ProjectProfile]:
    """Every project profile in the registry directory, ordered by id.

    A file that cannot be parsed raises rather than being skipped: a registry that quietly omits a
    broken project is worse than one that refuses to start.
    """
    directory = Path(projects_dir) if projects_dir is not None else PROJECTS_DIR
    if not directory.is_dir():
        return []
    profiles: list[ProjectProfile] = []
    seen: dict[str, Path] = {}
    for path in sorted(directory.glob("*.yaml")):
        if path.name in {"registry.yaml", "README.yaml"}:
            continue
        raw = _read_yaml(path)
        if "project" not in raw:
            # A non-project YAML in this directory is an error, not something to ignore quietly.
            raise ProjectConfigError(f"{path} is not a project profile (no 'project' key)")
        raw_id = str(raw.get("project") or "").strip()
        if raw_id in seen:
            raise ProjectConfigError(f"duplicate project id {raw_id!r}: {seen[raw_id]} and {path}")
        seen[raw_id] = path
        profiles.append(load_project(raw_id, projects_dir=directory))
    return profiles


def active_projects(*, projects_dir: Path | None = None) -> list[ProjectProfile]:
    """The projects the pipeline may analyse for today."""
    return [profile for profile in list_projects(projects_dir=projects_dir) if profile.active]


def project_ids(*, projects_dir: Path | None = None) -> list[str]:
    return [profile.id for profile in list_projects(projects_dir=projects_dir)]
