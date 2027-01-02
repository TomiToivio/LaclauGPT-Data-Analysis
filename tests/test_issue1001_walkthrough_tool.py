"""The tools/walkthrough_synthetic_record.py runs without a model (issue #1001).

This is a regression test for issue #1001 step 5–6: synthetic walkthrough + quality gates.
If the script changes its output shape (missing stage, different entities), this fails.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "walkthrough_synthetic_record.py"


def load_module():
    """Import the script as a module for testing."""
    spec = importlib.util.spec_from_file_location("walkthrough_synthetic_record", SCRIPT)
    assert spec and spec.loader, f"Cannot load {SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules["walkthrough_synthetic_record"] = module
    spec.loader.exec_module(module)
    return module


def test_run_without_network(capsys):
    """Main entry point runs with fixed payloads and returns exit code 0."""
    module = load_module()
    rc = module.main()
    assert rc == 0, "walkthrough_synthetic_record.py must return 0 on success"
    out = capsys.readouterr().out
    assert "SYNTHETIC RECORD WALKTHROUGH" in out
    assert "source_url unchanged" in out
    assert "True" in out[-20:]  # last line should say True


def test_all_stages_present_in_output(tmp_path, capsys):
    """Every pipeline stage appears in the stage_outputs section of the output."""
    module = load_module()
    rc = module.main()
    assert rc == 0
    out = capsys.readouterr().out
    required_stages = ["preprocess", "summary", "discourse", "postprocess"]
    for stage in required_stages:
        assert stage in out, f"{stage} should appear in stage output"


def test_produces_deterministic_output(capsys):
    """Running twice gives identical structured output (excluding transient lines)."""
    module = load_module()
    module.main()
    first_out = capsys.readouterr().out

    # Re-import to reset FakeProvider state
    del sys.modules["walkthrough_synthetic_record"]
    module = load_module()
    module.main()
    second_out = capsys.readouterr().out

    # Split on known sections; compare only the AFTER block content
    first_after = first_out.split("AFTER")[1] if "AFTER" in first_out else ""
    second_after = second_out.split("AFTER")[1] if "AFTER" in second_out else ""
    assert first_after.strip() == second_after.strip(), (
        "Two runs must produce identical 'AFTER' output"
    )


def test_topics_are_stringable():
    """Regression: analysis.topics yielded Topic objects, not strings (previously caused TypeError)."""
    module = load_module()
    record = module.run()
    analysis = record.analysis
    topics = ", ".join(t.label if hasattr(t, "label") else str(t) for t in analysis.topics)
    assert isinstance(topics, str), "Topics must be joinable as strings"
    assert len(topics) > 0, "At least one topic label should be present"


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
