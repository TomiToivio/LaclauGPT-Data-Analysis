"""The activation gate for the approved Stage 1 v2 prompts (#853).

The prompts themselves are packaged in ``stage1_v2_resources`` (PR #855): six versioned resources, loadable
through the canonical library, with an explicit renderer and resource/rendered hashes. This module adds the two
things that package deliberately left open — **who may turn them on**, and **what a run records when it does**.

Activation is data, not code. A study opts in in its own configuration with ``stage1_v2_prompts: true``;
:func:`activation_requested` reads that flag and refuses a non-boolean, because a ``"yes"`` string switching on a
scientific choice is exactly the kind of accident a config file produces. :func:`activation_report` lists the
resources with their hashes and always reports ``runtime_wired: false``: the locked Stage 1 steps still do not
import any of this, and a report that implied otherwise would misdescribe the instrument.

:func:`accepted_prompt_refs` is what the evidence manifest checks against. A Stage 1 output sealed with anything
other than these six refs is not the accepted reading, and the handoff can refuse it by name.
"""

from __future__ import annotations

import json
from typing import Any, Mapping

from .prompt_library import PromptResource, load_prompt
from .stage1_v2_resources import STEP_IDS

VERSION = "v2"
COMMON_ID = "stage1.common"

#: Recorded here rather than in the prompt text, so the resource bodies stay exactly as approved.
ACCEPTED_ON = "2026-12-10"
ACCEPTED_BY = "Tomi Toivio"

CONFIG_KEY = "stage1_v2_prompts"


def step_prompt_id(step: int) -> str:
    """The library ID for one step, using the packaging module's own step names."""
    if step not in STEP_IDS:
        raise KeyError(f"unknown Stage 1 v2 step {step!r}; expected one of {sorted(STEP_IDS)}")
    return f"stage1.{STEP_IDS[step]}"


def load_step(step: int) -> PromptResource:
    """Load one step prompt (1-5). The common instruction is :func:`load_common`."""
    return load_prompt(step_prompt_id(step), version=VERSION)


def load_common() -> PromptResource:
    return load_prompt(COMMON_ID, version=VERSION)


def accepted_prompt_refs() -> set[str]:
    """The six ``id:version`` refs a run must record to count as the accepted Stage 1 v2 reading."""
    refs = {f"{COMMON_ID}:{VERSION}"}
    refs.update(f"{step_prompt_id(step)}:{VERSION}" for step in STEP_IDS)
    return refs


def accepted_provenance() -> tuple[dict[str, str], ...]:
    """Provenance block for the accepted set, in the shape the manifest seals."""
    resources = [load_common(), *(load_step(step) for step in sorted(STEP_IDS))]
    return tuple(
        {
            "prompt_id": resource.id,
            "prompt_version": resource.version,
            "prompt_sha256": resource.sha256,
            "prompt_path": resource.path,
            "accepted_on": ACCEPTED_ON,
        }
        for resource in resources
    )


def activation_requested(config: Mapping[str, Any] | None) -> bool:
    """Whether a study asked for the approved prompts. Default false; a non-boolean is refused."""
    if not config:
        return False
    value = config.get(CONFIG_KEY, False)
    if not isinstance(value, bool):
        raise ValueError(
            f"{CONFIG_KEY} must be a boolean, not {type(value).__name__}; "
            "a truthy string would enable a scientific choice by accident"
        )
    return value


def activation_report(config: Mapping[str, Any] | None) -> dict[str, Any]:
    """What activation means for this configuration — including that nothing is wired.

    ``runtime_wired`` stays false until a separately authorised change edits the TOMI-LOCKED Stage 1 steps.
    """
    requested = activation_requested(config)
    return {
        "requested": requested,
        "status": "requested_not_wired" if requested else "disabled",
        "runtime_wired": False,
        "accepted_on": ACCEPTED_ON,
        "prompts": [
            {
                "prompt_id": entry["prompt_id"],
                "version": entry["prompt_version"],
                "sha256": entry["prompt_sha256"],
                "path": entry["prompt_path"],
            }
            for entry in accepted_provenance()
        ],
        "next_step": (
            "wiring these resources into multimodality/ or laclaugpt/step_* is a separate change that needs "
            "the owner's specific authorisation for that file and step"
        ),
    }


def report_json(config: Mapping[str, Any] | None = None) -> str:
    """Deterministic JSON for a run manifest or a review note."""
    return json.dumps(activation_report(config), indent=2, sort_keys=True)


__all__ = [
    "ACCEPTED_BY",
    "ACCEPTED_ON",
    "COMMON_ID",
    "CONFIG_KEY",
    "VERSION",
    "accepted_prompt_refs",
    "accepted_provenance",
    "activation_report",
    "activation_requested",
    "load_common",
    "load_step",
    "report_json",
    "step_prompt_id",
]
