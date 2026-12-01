"""The README's step map must match the code, and its links must resolve (#636).

A map that is written once and never checked is worse than no map: a researcher follows it, lands in a renamed
module, and concludes the documentation is decorative. These tests make the map a build artefact and make every
link in it a fact the test suite can verify.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("steps_map", REPO / "tools" / "steps_map.py")
assert SPEC and SPEC.loader
steps_map = importlib.util.module_from_spec(SPEC)
sys.modules["steps_map"] = steps_map
SPEC.loader.exec_module(steps_map)

README = (REPO / "README.md").read_text(encoding="utf-8")


class TestTheMapIsGenerated:
    def test_every_mapped_file_exists(self):
        for row in steps_map.build_rows():
            for repo_path, _shown in row["files"]:
                assert (REPO / repo_path).is_file(), repo_path

    def test_every_mapped_file_is_a_module_a_reader_can_open(self):
        for row in steps_map.build_rows():
            for repo_path, _shown in row["files"]:
                tree = ast.parse((REPO / repo_path).read_text(encoding="utf-8"))
                assert ast.get_docstring(tree), f"{repo_path} has no module docstring"

    def test_the_map_matches_the_repository(self):
        assert steps_map.check(README) == []

    def test_the_map_lists_the_stages_in_pipeline_order(self):
        """The runner's own docstring is the authority on order; the map must not reorder it."""
        runner = (REPO / "src/laclaugpt_data_analysis/stages/runner.py").read_text(encoding="utf-8")
        stages = ["preprocess", "summary", "laclau", "postprocess", "discourse graph"]
        positions = [runner.find(f"-> {name}") for name in stages]

        assert all(position > 0 for position in positions), positions
        assert positions == sorted(positions)

    def test_the_optional_stages_are_marked_optional(self):
        labels = [row["label"] for row in steps_map.build_rows()]
        optional = [label for label in labels if "optional" in label]

        assert optional, "the relevance gate is off by default and the table should say so"


class TestTheReadmeIsReadable:
    def test_the_map_block_is_present_once(self):
        assert README.count(steps_map.BEGIN) == 1
        assert README.count(steps_map.END) == 1

    def test_the_front_matter_has_one_way_to_find_the_analysis_not_two(self):
        """The README carried two different "Find and run the analysis" sections; a reader had to pick one."""
        assert README.count("## Find and run the analysis") == 1

    def test_every_relative_link_in_the_first_sixty_lines_resolves(self):
        head = "\n".join(README.splitlines()[:70])
        broken = []
        for link in re.findall(r"\]\(([^)]+)\)", head):
            if link.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = link.split("#", 1)[0]
            if target and not (REPO / target).exists():
                broken.append(link)
        assert broken == []

    def test_the_walkthrough_exists_and_links_the_five_step_files(self):
        walkthrough = REPO / "docs/RESEARCHER_WALKTHROUGH.md"

        assert walkthrough.is_file()
        text = walkthrough.read_text(encoding="utf-8")
        for row in steps_map.build_rows():
            for _repo_path, shown in row["files"]:
                assert shown in text, f"the walkthrough does not mention {shown}"
