"""The three switches, in one place, read from the environment (#273).

Preprocessing, the light local model and filtering are separate switches on purpose. During testing
the owner wants preprocessing and the Ollama preanalysis **on** while filtering is **off**: the
pipeline should record what it *would* drop without dropping anything, so the evidence can be
inspected before it starts deciding.

    LACLAUGPT_STAGE0_ENABLED=1       preprocessing runs at all
    LACLAUGPT_STAGE0_OLLAMA=1        the light local model is asked about signifiers
    LACLAUGPT_STAGE0_FILTERING=1     a "drop" decision is applied; 0 = record it and continue
    LACLAUGPT_STAGE0_DISPATCH=1      Stage 1 refuses held records at enqueue and at worker start
    LACLAUGPT_STAGE0_DEBUG=1         verbose stage0.* logging (default on: this is a test phase)
    LACLAUGPT_STAGE0_MODEL=gemma4:e2b

Nothing here turns itself on: every switch defaults to off, and the defaults are what a fresh
checkout and a new study get.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

LOGGER = logging.getLogger("laclaugpt.stage0.settings")

DEFAULT_MODEL = "gemma4:e2b"


def _flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Stage0Settings:
    enabled: bool = False
    ollama: bool = False
    filtering: bool = False
    dispatch_enforcement: bool = False
    debug: bool = True
    model: str = DEFAULT_MODEL

    @classmethod
    def from_env(cls) -> "Stage0Settings":
        settings = cls(
            enabled=_flag("LACLAUGPT_STAGE0_ENABLED"),
            ollama=_flag("LACLAUGPT_STAGE0_OLLAMA"),
            filtering=_flag("LACLAUGPT_STAGE0_FILTERING"),
            dispatch_enforcement=_flag("LACLAUGPT_STAGE0_DISPATCH"),
            debug=_flag("LACLAUGPT_STAGE0_DEBUG", True),
            model=(os.environ.get("LACLAUGPT_STAGE0_MODEL") or DEFAULT_MODEL).strip(),
        )
        settings.apply_logging()
        LOGGER.debug("stage0 settings from env: %s", settings.describe())
        return settings

    def apply_logging(self) -> None:
        level = logging.DEBUG if self.debug else logging.INFO
        logging.getLogger("laclaugpt.stage0").setLevel(level)

    def describe(self) -> dict[str, object]:
        """What every run logs once, so a log from yesterday explains itself."""
        return {
            "enabled": self.enabled,
            "ollama": self.ollama,
            "filtering": self.filtering,
            "dispatch_enforcement": self.dispatch_enforcement,
            "debug": self.debug,
            "model": self.model,
        }

    @property
    def shadow(self) -> bool:
        """Preprocessing on, filtering off: decisions are recorded, nothing is dropped."""
        return self.enabled and not self.filtering
