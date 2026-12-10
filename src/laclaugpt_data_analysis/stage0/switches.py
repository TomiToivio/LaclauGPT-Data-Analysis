"""The four switches that decide how much Stage 0 is allowed to do (#273).

Stage 0 can *look*, *judge* and *act*, and those are three different permissions:

* `enabled` — Stage 0 runs at all;
* `model` — a light local model is asked about entities and signifiers; empty means the deterministic
  baseline alone;
* `filtering` — a `hold` or `rejected` decision actually stops a record;
* `dispatch` — Stage 1 refuses held records at enqueue and at worker start.

With **filtering off**, the pipeline still computes the policy decision but runs the gate in
`enrich_only` mode, which approves everything and keeps the evidence. That is the configuration the
owner asked to test first: see what the gate thinks without letting it act. With filtering on, the
configured mode applies and a hold becomes a hold.

Everything defaults to off, and the switches only ever *reduce* what Stage 0 does: reading them can
turn a strict mode into `enrich_only`, never the reverse.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Mapping

from .contract import Stage0Config

LOGGER = logging.getLogger("laclaugpt.stage0.switches")

SHADOW_MODE = "enrich_only"
DEFAULT_MODEL = "gemma4:e2b"


def _flag(env: Mapping[str, str], name: str, default: bool = False) -> bool:
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class SwitchState:
    enabled: bool = False
    model: str = ""
    filtering: bool = False
    dispatch: bool = False
    debug: bool = True

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "SwitchState":
        env = os.environ if env is None else env
        raw_model = str(env.get("LACLAUGPT_STAGE0_MODEL", "") or "").strip()
        state = cls(
            enabled=_flag(env, "LACLAUGPT_STAGE0_ENABLED"),
            model="" if raw_model.casefold() in {"", "0", "off", "none"} else raw_model,
            filtering=_flag(env, "LACLAUGPT_STAGE0_FILTERING"),
            dispatch=_flag(env, "LACLAUGPT_STAGE0_DISPATCH"),
            debug=_flag(env, "LACLAUGPT_STAGE0_DEBUG", True),
        )
        state.apply_logging()
        LOGGER.debug("stage0 switches: %s", state.describe())
        return state

    def apply_logging(self) -> None:
        logging.getLogger("laclaugpt.stage0").setLevel(
            logging.DEBUG if self.debug else logging.INFO
        )

    def describe(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "model": self.model or "off",
            "filtering": self.filtering,
            "dispatch": self.dispatch,
            "debug": self.debug,
        }

    @property
    def shadow(self) -> bool:
        """Stage 0 runs and judges, but is not allowed to stop a record."""
        return self.enabled and not self.filtering

    def apply(self, config: Stage0Config) -> Stage0Config:
        """Return the config this switch state actually executes."""
        if not self.shadow:
            return config
        if config.mode == SHADOW_MODE:
            return config
        LOGGER.debug("stage0 filtering off: mode %s -> %s", config.mode, SHADOW_MODE)
        return config.model_copy(update={"mode": SHADOW_MODE})


def load_switches(env: Mapping[str, str] | None = None) -> SwitchState:
    """Read the switches and log once what this run is allowed to do."""
    state = SwitchState.from_env(env)
    LOGGER.info(
        "stage0 enabled=%s model=%s filtering=%s dispatch=%s",
        state.enabled,
        state.model or "off",
        state.filtering,
        state.dispatch,
    )
    return state
