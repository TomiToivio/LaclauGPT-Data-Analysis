"""One pipeline, three runtime profiles: Laskin (default), CSC Roihu, Localhost (#642).

The analysis steps are the same code everywhere; what differs is *where* they run and *which*
models they may call. That difference belongs in one readable table, not in machine-name
conditionals scattered through the steps.

The three profiles, and the rules that matter:

* **laskin** — the default production profile. Text-only AI26 analysis, 24/7, the models already in
  use. No frame or video work: a video job is refused here rather than silently attempted.
* **roihu** — CSC HPC. The only profile that may run frame and video steps, because it is the only
  environment with the video-capable model. Video work routed elsewhere must fail loudly.
* **localhost** — a researcher's desktop. Text-only, cloud models by default, and the one explicit
  local model (`gemma4:e4b`) reserved for lightweight tasks. No silent fallback to a heavyweight
  local model.

Selecting a profile is explicit and persistent: the environment wins, then a small opt-in file, then
the default. The selected profile is meant to be printed before work starts, so a researcher never
has to guess which models are answering.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

ProfileName = Literal["laskin", "roihu", "localhost"]

#: Deliberately *not* ``LACLAUGPT_PROFILE``: Laskin's production env already sets that to
#: ``linux-server-distributed``, the deployment profile used by ``config.py``. Reusing the name would
#: have made every production process raise "unknown runtime profile" on first import — the check
#: that caught it is recorded in the tests.
PROFILE_ENV = "LACLAUGPT_RUNTIME_PROFILE"
PROFILE_FILE_ENV = "LACLAUGPT_RUNTIME_PROFILE_FILE"

#: Values the deployment already uses, understood here as aliases rather than errors.
ALIASES: dict[str, str] = {
    "linux-server-distributed": "laskin",
}
DEFAULT_PROFILE_FILE = Path("~/.config/laclaugpt/profile")

DEFAULT_PROFILE: ProfileName = "laskin"

#: Capabilities a profile may or may not have. A step declares what it needs.
Capability = Literal["text", "frame", "video"]

#: Step identifiers, matching the pipeline's real modules rather than a conceptual 0–9 list.
STEPS: tuple[str, ...] = (
    "step0",
    "preprocess",
    "frame",
    "video",
    "summary",
    "laclau",
    "postprocess",
    "evidence",
    "graph",
    "dna",
    "sna",
)


class ProfileError(ValueError):
    """A profile name or configuration is invalid."""


class UnsupportedModalityError(RuntimeError):
    """This profile cannot run this step's modality; refusing is the only safe answer."""


@dataclass(frozen=True)
class RuntimeProfile:
    """Where the pipeline runs, and what it may call while it is there."""

    name: ProfileName
    description: str
    capabilities: frozenset[str]
    models: dict[str, str] = field(default_factory=dict)
    default_model: str = ""
    cloud_allowed: bool = False
    always_on: bool = False
    #: Profile-specific setup that a run must satisfy before it can be trusted.
    requires_env: tuple[str, ...] = ()

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities

    def model_for(self, step: str) -> str:
        """The model this profile would use for ``step``, with ``${VAR}`` resolved from the env.

        An unmapped step falls back to the profile default. It never invents a model: an empty
        mapping, an empty default, or an unset required variable is an error, not a guess.
        """
        model = self.models.get(step) or self.default_model
        if not model:
            raise ProfileError(
                f"profile {self.name!r} has no model for step {step!r} and no default"
            )
        return _expand(model, profile=self.name)

    def require(self, capability: str) -> None:
        """Refuse a step this profile cannot run, naming where it belongs instead."""
        if self.supports(capability):
            return
        if capability in {"frame", "video"}:
            raise UnsupportedModalityError(
                f"profile {self.name!r} cannot run {capability!r} analysis: "
                "frame and video steps are Roihu-only"
            )
        raise UnsupportedModalityError(
            f"profile {self.name!r} does not support {capability!r} analysis"
        )


#: Laskin is the production default. The models here are the ones already in use: the AI26 worker
#: calls ``gemma4:12b`` and the optional Step 0 gate defaults to ``d3:4b``. Changing this table is a
#: production decision, not a refactor.
LASKIN = RuntimeProfile(
    name="laskin",
    description="Production default: AI26 text analysis, 24/7, existing models and schedule.",
    capabilities=frozenset({"text"}),
    models={
        "step0": "d3:4b",
        "summary": "gemma4:12b",
        "laclau": "gemma4:12b",
        "dna": "gemma4:12b",
        "sna": "gemma4:12b",
    },
    default_model="gemma4:12b",
    cloud_allowed=False,
    always_on=True,
)

#: Roihu is the only multimodal environment. The concrete vLLM video model is deployment
#: configuration, so it is required from the environment rather than guessed here.
ROIHU = RuntimeProfile(
    name="roihu",
    description="CSC Roihu: full pipeline including frame and video steps; the only multimodal profile.",
    capabilities=frozenset({"text", "frame", "video"}),
    models={"frame": "${LACLAUGPT_ROIHU_VIDEO_MODEL}", "video": "${LACLAUGPT_ROIHU_VIDEO_MODEL}"},
    default_model="${LACLAUGPT_ROIHU_TEXT_MODEL}",
    cloud_allowed=True,
    always_on=False,
    requires_env=("LACLAUGPT_ROIHU_TEXT_MODEL", "LACLAUGPT_ROIHU_VIDEO_MODEL"),
)

#: Localhost is for a researcher's desktop: cloud models first, one small local model, text only.
LOCALHOST = RuntimeProfile(
    name="localhost",
    description="Manual development: text only, Ollama Cloud models, verbose logging.",
    capabilities=frozenset({"text"}),
    models={
        "step0": "clef:27b-cloud",
        "summary": "gemma4:31b-cloud",
        "laclau": "gemma4:31b-cloud",
        "postprocess": "gemma4:31b-cloud",
        "dna": "gemma4:31b-cloud",
    },
    default_model="gemma4:31b-cloud",
    cloud_allowed=True,
    always_on=False,
)

PROFILES: dict[str, RuntimeProfile] = {
    profile.name: profile for profile in (LASKIN, ROIHU, LOCALHOST)
}

#: The model Localhost may run locally, and only for explicitly lightweight tasks.
LOCALHOST_LOCAL_MODEL = "gemma4:e4b"


def _expand(value: str, *, profile: str) -> str:
    """Resolve a ``${VAR}`` model name from the environment, or refuse."""
    if not (value.startswith("${") and value.endswith("}")):
        return value
    variable = value[2:-1]
    resolved = (os.environ.get(variable) or "").strip()
    if not resolved:
        raise ProfileError(
            f"profile {profile!r} requires {variable} to name its model; it is not set"
        )
    return resolved


def profile_file() -> Path:
    explicit = (os.environ.get(PROFILE_FILE_ENV) or "").strip()
    return Path(explicit).expanduser() if explicit else DEFAULT_PROFILE_FILE


def read_persisted_profile() -> str | None:
    """The opt-in profile file, or None when it does not exist.

    A file that exists but is unreadable or names an unknown profile raises: a silent fallback
    would run production models while the researcher believed they had selected Localhost.
    """
    path = profile_file()
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ProfileError(f"cannot read profile file {path}: {exc}") from exc
    return text or None


def resolve_profile(explicit: str | None = None) -> RuntimeProfile:
    """Resolve the profile: explicit argument, then environment, then file, then Laskin."""
    for candidate in (explicit, os.environ.get(PROFILE_ENV), read_persisted_profile()):
        if candidate and str(candidate).strip():
            return get_profile(str(candidate).strip())
    return PROFILES[DEFAULT_PROFILE]


def get_profile(name: str) -> RuntimeProfile:
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    if key not in PROFILES:
        known = ", ".join(sorted(PROFILES))
        raise ProfileError(f"unknown runtime profile {name!r}; known profiles: {known}")
    return PROFILES[key]


def persist_profile(name: str, *, path: Path | None = None) -> Path:
    """Write the opt-in selection, so plain ``python step_*.py`` commands use it."""
    profile = get_profile(name)  # validates before writing
    target = Path(path).expanduser() if path is not None else profile_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(profile.name + "\n", encoding="utf-8")
    return target


def missing_requirements(profile: RuntimeProfile) -> list[str]:
    """Environment variables this profile needs and does not have."""
    return [name for name in profile.requires_env if not (os.environ.get(name) or "").strip()]


def describe(profile: RuntimeProfile) -> str:
    """The lines a run prints before it starts work."""
    lines = [
        f"runtime profile: {profile.name} — {profile.description}",
        f"capabilities: {', '.join(sorted(profile.capabilities))}",
        f"cloud allowed: {'yes' if profile.cloud_allowed else 'no'}",
        f"always on: {'yes' if profile.always_on else 'no'}",
        f"default model: {profile.default_model}",
    ]
    for step in STEPS:
        model = profile.models.get(step)
        if model:
            lines.append(f"  {step}: {model}")
    missing = missing_requirements(profile)
    if missing:
        lines.append(f"missing configuration: {', '.join(missing)}")
    return "\n".join(lines)
