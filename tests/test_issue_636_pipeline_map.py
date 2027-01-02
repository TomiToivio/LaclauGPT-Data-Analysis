"""The README step map must point at files that exist (#636).

Documentation drifts when a step is renamed and the table is not. This test is deliberately
small: it checks the promises the README makes, not the wording of every paragraph.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"


def _readme() -> str:
    return README.read_text(encoding="utf-8")


def test_the_readme_has_one_pipeline_map() -> None:
    text = _readme()

    assert text.count("## Find and run the analysis") == 1
    assert "Active analysis pipeline — one main file per step" in text
    assert "The files under" in text and "human-owned readable scaffold" in text


def test_every_active_stage_file_named_in_the_map_exists() -> None:
    text = _readme()
    expected = {
        "src/laclaugpt_data_analysis/stages/runner.py",
        "src/laclaugpt_data_analysis/stages/preprocess.py",
        "src/laclaugpt_data_analysis/stages/frame.py",
        "src/laclaugpt_data_analysis/stages/ai26_visual.py",
        "src/laclaugpt_data_analysis/stages/summary.py",
        "src/laclaugpt_data_analysis/stages/laclau.py",
        "src/laclaugpt_data_analysis/stages/postprocess.py",
        "src/laclaugpt_data_analysis/stages/graph.py",
        "src/laclaugpt_data_analysis/relevance_gate.py",
        "src/laclaugpt_data_analysis/distributed_worker/handler.py",
    }

    for relative in expected:
        assert f"]({relative})" in text, relative
        assert (ROOT / relative).is_file(), relative


def test_every_markdown_link_to_a_source_file_resolves() -> None:
    text = _readme()

    for relative in re.findall(r"\]\((src/[^)#]+\.py)\)", text):
        assert (ROOT / relative).is_file(), relative


def test_the_walkthrough_is_linked_and_its_source_links_resolve() -> None:
    readme = _readme()
    walkthrough = ROOT / "docs" / "ACTIVE_PIPELINE_WALKTHROUGH.md"

    assert "docs/ACTIVE_PIPELINE_WALKTHROUGH.md" in readme
    assert walkthrough.is_file()
    body = walkthrough.read_text(encoding="utf-8")
    for relative in re.findall(r"\]\(\.\./(src/[^)#]+\.py)\)", body):
        assert (ROOT / relative).is_file(), relative
