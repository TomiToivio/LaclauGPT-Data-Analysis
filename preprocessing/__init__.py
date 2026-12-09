"""Stage 0 preprocessing step: language, entities, signifiers (#841).

See `step_0_preprocess.py` for the pipeline and the three rules it enforces: nothing is deleted, a
model failure is a hold rather than a rejection, and only English and Finnish are processed for now.

Imports are lazy so that `python -m preprocessing.step_0_preprocess` does not load the step module
twice (once from here, once as `__main__`).
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "Signifier",
    "SignifierList",
    "Step0Result",
    "load_signifiers",
    "process_record",
    "run",
    "summarize",
]

_EXPORTS = {
    "Signifier": ("signifiers", "Signifier"),
    "SignifierList": ("signifiers", "SignifierList"),
    "load_signifiers": ("signifiers", "load_signifiers"),
    "Step0Result": ("step_0_preprocess", "Step0Result"),
    "process_record": ("step_0_preprocess", "process_record"),
    "run": ("step_0_preprocess", "run"),
    "summarize": ("step_0_preprocess", "summarize"),
}


def __getattr__(name: str) -> Any:
    if name not in _EXPORTS:
        raise AttributeError(name)
    from importlib import import_module

    module_name, attribute = _EXPORTS[name]
    return getattr(import_module(f".{module_name}", __name__), attribute)
