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
* **A profile declares a lifecycle, not just a switch.** `status` says whether a study is active,
  planned or historical (#653). Only `active` studies are schedulable; a planned study is a written
  intention, and a historical one is a reproducibility case — neither may be picked up by a run.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

#: Where project profiles live in this repository.
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "config" / "projects"

#: A profile must declare at least these keys. Everything else is project-specific.
REQUIRED_KEYS = ("project", "dataset", "analysis")

#: The lifecycle states a study can declare (#653). Only `active` may be scheduled.
#:
#: `planned` is a written intention that a later run must not pick up by accident; `historical` is a
#: reproducibility case whose data are usually restricted. Both are loaded, listed and validated — they
#: are simply not candidates for scheduling.
STUDY_STATUSES = ("active", "planned", "historical")

#: Version pointers a study may pin, so a rerun can name the exact policies it used (#653).
POLICY_VERSION_KEYS = (
    "relevance_policy_version",
    "question_set_version",
    "codebook_version",
    "context_policy_version",
)


class ProjectConfigError(ValueError):
    """A project profile is missing, malformed, or ambiguous."""


@dataclass(frozen=True)
class ProjectProfile:
    """One study's configuration, as the pipeline sees it."""

    id: str
    title: str
    path: Path
    status: str
    version: int
    family_id: str
    scope: str
    raw: dict[str, Any] = field(repr=False)

    @property
    def active(self) -> bool:
        """True only for a study the pipeline may schedule.

        Kept as a property rather than a stored flag so `active` and `status` cannot disagree: the
        registry derives the boolean from the lifecycle state, which is the declaration of record.
        """
        return self.status == "active"

    @property
    def policy_versions(self) -> dict[str, str]:
        """The version pointers this study pinned, e.g. its codebook and question-set versions."""
        return {
            key: str(self.raw[key])
            for key in POLICY_VERSION_KEYS
            if self.raw.get(key) not in (None, "")
        }

    #: Convenience accessors. They never invent a value: an absent key is None.
    @property
    def window(self) -> dict[str, Any] | None:
        """The dataset time window for this project (start/end dates).

        Returns a shallow copy of the ``dataset.window`` dict from the YAML
        file when present; ``None`` when not configured.
        """
        value = self.raw.get("dataset", {}).get("window")
        return dict(value) if isinstance(value, dict) else None

    @property
    def languages(self) -> list[str]:
        """The ISO-language codes this project analyses (e.g. ``["fi", "en"]``)."""
        value = self.raw.get("dataset", {}).get("languages") or []
        return [str(item) for item in value]

    @property
    def contexts(self) -> dict[str, str]:
        """Mapping of context-name to label (e.g. ``{"finland": "Finland")``)."""
        value = self.raw.get("contexts") or {}
        return {str(k): str(v) for k, v in value.items()}

    @property
    def codebook(self) -> dict[str, Any]:
        """The project's codebook definition — classification vocabulary and rules."""
        value = self.raw.get("codebook") or {}
        return dict(value) if isinstance(value, dict) else {}

    @property
    def questions(self) -> str | None:
        """The project's additive question pack, if it has one."""
        value = (self.raw.get("questions") or {}).get("pack")
        return str(value) if value else None

    @property
    def programme_members(self) -> list[str]:
        """The studies this umbrella lists as its members, if it is an umbrella.

        The list lives on the umbrella rather than as a `parent:` key on each member. Two reasons: a
        study cannot silently join a programme nobody listed it in, and a member's own profile stays
        free of other studies' identifiers, which is what keeps a planned study from looking as if it
        borrowed an active study's method.
        """
        value = self.raw.get("programme_members") or []
        if isinstance(value, str):
            value = [value]
        return [str(item).strip() for item in value if str(item).strip()]

    @property
    def data_boundary(self) -> str:
        """Whether this study's records may be pooled with its programme siblings.

        Defaults to ``separate``, which is the safe direction: pooling is an explicit declaration, and
        a missing declaration must never be read as permission to pool restricted material.
        """
        value = self.raw.get("data_boundary")
        return str(value).strip() if value not in (None, "") else "separate"

    def as_study_definition(self, *, relevance_policy_version: str = ""):
        """Build the versioned definition a membership verdict must cite (#653).

        The registry knows *what* a study is; `StudyDefinition` needs the *versions* that make a verdict
        reproducible. Most come straight from the profile. One is never guessed: the relevance policy the
        verdict was produced under. A study that retains everything still has a relevance policy, and a
        verdict citing a version nobody selected looks complete while being impossible to re-check.

        So the caller either declares it in the profile or passes it here, and two different answers are
        a contradiction rather than a preference.

        `StudyDefinition` is imported lazily: the membership contract is a downstream consumer, and this
        module must stay importable on its own.
        """
        from .study_membership import StudyDefinition

        declared = str(self.raw.get("relevance_policy_version") or "").strip()
        supplied = str(relevance_policy_version or "").strip()
        if declared and supplied and declared != supplied:
            raise ProjectConfigError(
                f"study {self.id!r} disagrees about its relevance policy version: "
                f"profile declares {declared!r}, caller supplied {supplied!r}"
            )
        policy_version = declared or supplied
        if not policy_version:
            raise ProjectConfigError(
                f"study {self.id!r} has no relevance policy version: declare "
                f"'relevance_policy_version' in {self.path.name} or pass one; a verdict must cite the "
                f"policy it was produced under"
            )
        return StudyDefinition(
            study_id=self.id,
            version=self.version,
            status=self.status,
            relevance_policy_version=policy_version,
            scope=self.scope,
            family_id=self.family_id or None,
            question_set_version=self.raw.get("question_set_version"),
            codebook_version=self.raw.get("codebook_version"),
            context_policy_version=self.raw.get("context_policy_version"),
        )


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ProjectConfigError(f"project profile is unreadable or malformed: {path}") from exc
    if not isinstance(payload, dict):
        raise ProjectConfigError(f"project profile must be a mapping: {path}")
    return payload


def _validation_status(raw: dict[str, Any], path: Path, project_id: str) -> str:
    """Resolve the study's lifecycle state, refusing anything ambiguous (#653).

    A profile may still carry the older `active: true|false` flag. It is accepted only as a
    *consistency check*: when both are present they must agree, because a study that is `planned` but
    flagged active would be scheduled by one reader of the config and skipped by the next.
    """
    declared = raw.get("status")
    legacy_active = raw.get("active")
    if "active" in raw and not isinstance(legacy_active, bool):
        raise ProjectConfigError(
            f"project profile {project_id!r}: active must be a boolean: {path}"
        )
    if declared is None and "status" not in raw:
        if legacy_active is None:
            # Profiles written before #653 declared nothing and were treated as active. Keeping that
            # default is what makes this change additive: a missing field must not silently stop a
            # study that has been running for months.
            return "active"
        return "active" if bool(legacy_active) else "planned"
    status = "" if declared is None else str(declared).strip()
    if not status:
        # Present but empty (`status:` or `status: null`) is a mistake, not a default.
        raise ProjectConfigError(
            f"project profile {project_id!r} declares an empty 'status' "
            f"(expected one of: {', '.join(STUDY_STATUSES)}): {path}"
        )
    if status not in STUDY_STATUSES:
        raise ProjectConfigError(
            f"project profile {project_id!r} declares unknown status {status!r} "
            f"(expected one of: {', '.join(STUDY_STATUSES)}): {path}"
        )
    if legacy_active is not None and bool(legacy_active) != (status == "active"):
        raise ProjectConfigError(
            f"project profile {project_id!r} disagrees with itself: "
            f"status={status!r} but active={bool(legacy_active)}: {path}"
        )
    return status


def _study_version(raw: dict[str, Any], path: Path, project_id: str) -> int:
    """A study definition is versioned; a version that is not a positive integer is a typo."""
    value = raw.get("version", 1)
    # The first shadow-study profiles used v-prefixed versions; normalize that spelling.
    if isinstance(value, str) and re.fullmatch(r"v[1-9][0-9]*", value):
        value = int(value[1:])
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ProjectConfigError(
            f"project profile {project_id!r} has invalid version {value!r} "
            f"(expected a positive integer): {path}"
        )
    return value


def _validate_policy_versions(raw: dict[str, Any], path: Path, project_id: str) -> None:
    """Version pointers must name something: an empty pointer is a promise the pipeline cannot keep."""
    for key in POLICY_VERSION_KEYS:
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, str) or not value.strip():
            raise ProjectConfigError(
                f"project profile {project_id!r} has invalid {key}={value!r} "
                f"(expected a non-empty string): {path}"
            )


def load_project(project_id: str, *, projects_dir: Path | None = None) -> ProjectProfile:
    """Load one project profile by id, failing closed with a named error."""
    if not project_id or not str(project_id).strip():
        raise ProjectConfigError("project id is required")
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

    title = str(raw.get("title") or (raw.get("dataset") or {}).get("title") or project_id)
    status = _validation_status(raw, path, project_id)
    version = _study_version(raw, path, project_id)
    _validate_policy_versions(raw, path, project_id)
    return ProjectProfile(
        id=project_id,
        title=title,
        path=path,
        status=status,
        version=version,
        family_id=str(raw.get("family_id") or ""),
        scope=str(raw.get("scope") or ""),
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
    """The studies the pipeline may analyse today: `status: active` only (#653)."""
    return [profile for profile in list_projects(projects_dir=projects_dir) if profile.active]


def schedulable(project_id: str, *, projects_dir: Path | None = None) -> ProjectProfile:
    """Load a study and refuse it unless it is active.

    Callers that are about to spend money or write results ask this rather than `load_project`:
    a planned study is a written intention and a historical one is a reproducibility case, and a run
    that picks either up is a mistake that produces plausible output for the wrong corpus.
    """
    profile = load_project(project_id, projects_dir=projects_dir)
    if not profile.active:
        raise ProjectConfigError(
            f"study {project_id!r} is {profile.status!r}, not 'active'; it cannot be scheduled"
        )
    return profile


def project_ids(*, projects_dir: Path | None = None) -> list[str]:
    """Return the IDs of all registered projects (active and inactive)."""
    return [profile.id for profile in list_projects(projects_dir=projects_dir)]


def _programme_parent(project_id: str, *, projects_dir: Path | None = None) -> str | None:
    """The umbrella that lists this study as a member, if exactly one does."""
    parents = [
        profile.id
        for profile in list_projects(projects_dir=projects_dir)
        if project_id in profile.programme_members
    ]
    if len(parents) > 1:
        raise ProjectConfigError(
            f"study {project_id!r} is listed as a member by more than one umbrella: "
            f"{', '.join(sorted(parents))}; a study belongs to one programme"
        )
    return parents[0] if parents else None


def programme_root(project_id: str, *, projects_dir: Path | None = None) -> str:
    """Follow the membership lists up to the umbrella that is nobody's member.

    Fails closed on the three ways a declaration can lie: a member that is not in the registry, a study
    listed by two umbrellas, and a chain that returns to a study it already passed through. A cycle is
    refused rather than broken at an arbitrary point, because "the root is whichever node we stopped
    at" makes every later membership query depend on iteration order.
    """
    seen: list[str] = []
    current = project_id
    while True:
        if current in seen:
            chain = " -> ".join([*seen, current])
            raise ProjectConfigError(f"programme cycle among studies: {chain}")
        seen.append(current)
        profile = load_project(current, projects_dir=projects_dir)
        if current in profile.programme_members:
            raise ProjectConfigError(f"study {current!r} lists itself as its own member")
        parent = _programme_parent(current, projects_dir=projects_dir)
        if parent is None:
            return current
        current = parent


def programme_members(programme: str, *, projects_dir: Path | None = None) -> list[ProjectProfile]:
    """Every study in a programme, ordered by id, including the umbrella itself.

    Membership is transitive: a member of a member is a member of the programme, because an umbrella
    that could not cover a sub-programme would force its members to be flattened into one level.
    """
    umbrella = load_project(programme, projects_dir=projects_dir)
    member_ids = set(umbrella.programme_members)
    pending = list(member_ids)
    while pending:
        current = pending.pop()
        profile = load_project(current, projects_dir=projects_dir)
        for member in profile.programme_members:
            if member not in member_ids:
                member_ids.add(member)
                pending.append(member)
    return [
        profile
        for profile in list_projects(projects_dir=projects_dir)
        if profile.id == programme or profile.id in member_ids
    ]
