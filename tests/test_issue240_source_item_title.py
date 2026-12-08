"""#240 — a corpus record with ``title: null`` must not abort the Qwen Cloud run.

Measured on NooPunk, 2026-12-08 21:40 EET: ``analysis/run.py`` built ``SourceItem(**item)``
and pydantic rejected one record with ``title: null`` (``string_type``), which raised out of
``_phase_1`` and ended the whole run with ``rc=1`` before anything was analysed. The next tick
picked different items and succeeded, so the defect is intermittent and silent: it costs a
cycle's work and leaves a green-looking schedule behind.

The fix is a normalisation step, not a looser model: ``title`` is a display field, and a
blank string is the honest value for a record that has no title.

Run: python -m pytest tests/test_issue240_source_item_title.py
"""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN_PY = ROOT / "analysis" / "run.py"


def _load_run_module():
    spec = importlib.util.spec_from_file_location("i240_analysis_run", RUN_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_module = _load_run_module()


def test_null_title_becomes_empty_string() -> None:
    assert run_module._source_item_kwargs({"source_id": "s1", "title": None})["title"] == ""


def test_missing_title_becomes_empty_string() -> None:
    assert run_module._source_item_kwargs({"source_id": "s1"})["title"] == ""


def test_real_title_is_preserved() -> None:
    assert (
        run_module._source_item_kwargs({"title": "Hallitus esittää"})["title"] == "Hallitus esittää"
    )


def test_the_record_is_not_mutated_in_place() -> None:
    item = {"source_id": "s1", "title": None}
    run_module._source_item_kwargs(item)
    assert item == {"source_id": "s1", "title": None}


def test_phase_1_uses_the_normalisation() -> None:
    """The helper existing is not the fix; being wired into the loop is."""
    source = inspect.getsource(run_module._phase_1)
    assert "SourceItem(**_source_item_kwargs(item))" in source
