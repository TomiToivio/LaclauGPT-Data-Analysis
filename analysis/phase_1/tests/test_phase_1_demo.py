"""The demonstration must keep running, and keep showing the cases it claims (#675).

A demo is documentation that executes. If it stops covering the thin-analysis failure or the
no-text skip, the documented behaviour and the code have parted company, and a reader would only
find out by running it.
"""

from __future__ import annotations

import importlib.util
import io
import pathlib
import sys
from contextlib import redirect_stdout

PHASE_1 = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PHASE_1))


def load_demo():
    spec = importlib.util.spec_from_file_location("phase1_demo", PHASE_1 / "demo.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["phase1_demo"] = module
    spec.loader.exec_module(module)
    return module


def test_the_demo_exits_clean():
    demo = load_demo()
    output = io.StringIO()

    with redirect_stdout(output):
        code = demo.main([])

    text = output.getvalue()
    assert code == 0, text
    assert "demo/text-only" in text and "demo/no-text" in text


def test_the_demo_shows_a_text_only_run_and_a_skip_that_is_not_a_failure():
    demo = load_demo()
    output = io.StringIO()

    with redirect_stdout(output):
        demo.main([])

    lines = {
        line.split()[0]: line for line in output.getvalue().splitlines() if line.startswith("demo/")
    }
    assert lines["demo/text-only"].split()[1:4] == ["d", "s", "s"]
    assert lines["demo/no-text"].split()[1:6] == ["s", "s", "s", "s", "s"]


def test_the_demo_shows_the_thin_analysis_being_refused():
    demo = load_demo()
    output = io.StringIO()

    with redirect_stdout(output):
        demo.main([])

    thin = next(line for line in output.getvalue().splitlines() if "demo/too-thin" in line)
    assert "F" in thin.split()[1:6], thin
    assert "at least 120 are required" in thin
