"""A versioned Stage 0 policy as a file, not as constructor arguments (#841).

`Stage0Config` is the object the runner executes; this module makes it something a researcher can
review, diff and pin. A policy that only exists in a call site cannot be versioned, and a decision
that does not name its version cannot be re-evaluated.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .contract import Stage0Config

#: Fields a policy file may set. Everything else in the file is a typo, and a typo in a policy is a
#: silent change of the gate's behaviour.
ALLOWED_KEYS = frozenset(Stage0Config.model_fields)


def load_config(path: str | Path) -> Stage0Config:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("a Stage 0 policy file must be a mapping")
    unknown = sorted(set(data) - ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"unknown Stage 0 policy key(s): {', '.join(unknown)}")
    return Stage0Config.model_validate(data)


def dump_config(config: Stage0Config) -> str:
    """Canonical YAML for review, with keys in schema order."""
    payload: dict[str, Any] = {name: getattr(config, name) for name in Stage0Config.model_fields}
    return yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
